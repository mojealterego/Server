"""Operator-authorized, resumable CAS replication over configured Rclone remotes.

Integrity is pinned by object AND manifest SHA-256. This is not consensus,
a distributed lease, or a guarantee of remote immutability or confidentiality.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import stat
import subprocess
import tempfile
import time
from .artifacts import ArtifactStore, _private_dir, _sync_directory, _check_digest, _open_regular
from .merkle import DEFAULT_CHUNK, make_manifest, validate_manifest, stage_from_reader

CHUNK = DEFAULT_CHUNK
MAX_OBJECT = 16 * 1024**3
MAX_MANIFEST = 512 * 1024
ROOT = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,63}:[A-Za-z0-9_-][A-Za-z0-9_.-]*(/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*\Z')
KEY = re.compile(r'(blocks/[a-f0-9]{64}|manifests/[a-f0-9]{64}\.json)\Z')

class ReplicationError(ValueError):
    pass

class Missing(ReplicationError):
    pass


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(manifest):
    return json.dumps(manifest,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')


class Replica:
    def __init__(self, root, *, rclone='rclone', env=None, timeout=120):
        if not isinstance(root,str) or len(root)>512 or not ROOT.fullmatch(root):
            raise ReplicationError('Expected named Rclone remote with safe relative vault path')
        if type(timeout) is not int or not 1<=timeout<=3600:
            raise ReplicationError('Invalid per-operation timeout')
        self.root=root;self.rclone=rclone;self.env=env;self.timeout=timeout

    def path(self,key):
        if not isinstance(key,str) or not KEY.fullmatch(key):
            raise ReplicationError('Invalid CAS remote key')
        return self.root+'/'+key

    def read(self,key,limit):
        if type(limit) is not int or not 0<=limit<=CHUNK:
            raise ReplicationError('Invalid read limit')
        try:
            with subprocess.Popen([self.rclone,'cat',self.path(key)],stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,env=self.env) as proc:
                deadline=time.monotonic()+self.timeout;data=bytearray()
                try:
                    with selectors.DefaultSelector() as sel:
                        sel.register(proc.stdout,selectors.EVENT_READ)
                        while True:
                            remaining=deadline-time.monotonic()
                            if remaining<=0 or not sel.select(remaining):raise ReplicationError('Remote read timeout')
                            part=os.read(proc.stdout.fileno(),min(65536,limit+1-len(data)))
                            if not part:break
                            data.extend(part)
                            if len(data)>limit:raise ReplicationError('Remote response exceeds bound')
                    rc=proc.wait(timeout=max(.01,deadline-time.monotonic()))
                    if rc in (3,4) and not data:raise Missing('Remote object not found')
                    if rc!=0:raise ReplicationError('Remote read failed')
                    return bytes(data)
                finally:
                    if proc.poll() is None:proc.kill();proc.wait()
        except (OSError,subprocess.SubprocessError) as exc:
            raise ReplicationError('Remote read failed') from exc

    def ensure(self,key,data):
        # Only explicit NOT_FOUND permits writing; do not interpret auth/network
        # failures as absence. Verify existing and newly written bytes alike.
        try:
            if self.read(key,len(data))!=data:raise ReplicationError('Existing remote object differs')
            return False
        except Missing:
            pass
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'block';path.write_bytes(data)
            try:
                subprocess.run([self.rclone,'copyto',str(path),self.path(key),'--immutable'],
                    stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                    env=self.env,timeout=self.timeout,check=True)
            except (OSError,subprocess.SubprocessError) as exc:
                raise ReplicationError('Remote upload failed') from exc
        if self.read(key,len(data))!=data:raise ReplicationError('Remote read-back mismatch')
        return True


    def list_keys(self, *, max_bytes=64*1024*1024, max_entries=250_000):
        """Read a bounded recursive inventory of CAS object keys (read-only)."""
        if type(max_bytes) is not int or not 1<=max_bytes<=256*1024*1024:
            raise ReplicationError('Invalid remote inventory byte bound')
        if type(max_entries) is not int or not 1<=max_entries<=1_000_000:
            raise ReplicationError('Invalid remote inventory entry bound')
        process=None
        output=bytearray()
        try:
            process=subprocess.Popen(
                [self.rclone,'lsf',self.root,'--recursive','--files-only','--format','p'],
                stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                env=self.env,shell=False,
            )
            if process.stdout is None:
                raise ReplicationError('Remote inventory pipe is unavailable')
            deadline=time.monotonic()+self.timeout
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout,selectors.EVENT_READ)
                while True:
                    remaining=deadline-time.monotonic()
                    if remaining<=0 or not selector.select(remaining):
                        raise ReplicationError('Remote inventory timeout')
                    part=os.read(process.stdout.fileno(),min(65536,max_bytes+1-len(output)))
                    if not part:
                        break
                    output.extend(part)
                    if len(output)>max_bytes:
                        raise ReplicationError('Remote inventory exceeds byte bound')
            try:
                code=process.wait(timeout=max(.01,deadline-time.monotonic()))
            except subprocess.TimeoutExpired as exc:
                raise ReplicationError('Remote inventory timeout') from exc
            if code!=0:
                raise ReplicationError('Remote inventory failed')
        except (OSError,subprocess.SubprocessError) as exc:
            raise ReplicationError('Remote inventory failed') from exc
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                if process.stdout is not None:
                    process.stdout.close()

        try:
            text=bytes(output).decode('ascii')
        except UnicodeDecodeError as exc:
            raise ReplicationError('Remote inventory contains non-ASCII paths') from exc
        if text and not text.endswith('\n'):
            raise ReplicationError('Remote inventory is truncated')
        keys=text[:-1].split('\n') if text else []
        if len(keys)>max_entries:
            raise ReplicationError('Remote inventory exceeds entry bound')
        if len(set(keys))!=len(keys):
            raise ReplicationError('Remote inventory contains duplicate keys')
        if any(not isinstance(key,str) or not KEY.fullmatch(key) for key in keys):
            raise ReplicationError('Remote inventory contains an unknown CAS key')
        return sorted(keys)


def _replicas(replicas):
    if not isinstance(replicas,list) or not 1<=len(replicas)<=8 or any(not isinstance(r,Replica) for r in replicas):
        raise ReplicationError('Expected 1..8 replicas')
    if len({r.root for r in replicas})!=len(replicas):raise ReplicationError('Duplicate replica roots')


def _manifest(store,sha):
    path=store._path(sha)
    fd,before=_open_regular(path)
    try:
        if before.st_size>MAX_OBJECT:raise ReplicationError('Artifact exceeds replication limit')
    finally:os.close(fd)
    m=make_manifest(path,chunk_size=CHUNK)
    if m['sha256']!=sha or m['size_bytes']>MAX_OBJECT:raise ReplicationError('Invalid local CAS object')
    return m


def _workers(workers):
    if type(workers) is not int or not 1<=workers<=8:
        raise ReplicationError("workers must be 1..8")


def push(store:ArtifactStore,sha,replicas,*,workers=1):
    _workers(workers)
    _replicas(replicas)
    path=store._path(sha);m=_manifest(store,sha);raw=encode(m)
    if len(raw)>MAX_MANIFEST:raise ReplicationError('Manifest exceeds bound')
    receipts=[]
    for replica in replicas:
        uploaded=0
        fd,before=_open_regular(path)
        try:
            with os.fdopen(os.dup(fd),'rb') as f, ThreadPoolExecutor(max_workers=workers) as pool:
                pending=[]; seen=set()
                for i,h in enumerate(m['chunks']):
                    n=min(CHUNK,m['size_bytes']-i*CHUNK);data=f.read(n)
                    if len(data)!=n or digest(data)!=h:raise ReplicationError('Local object changed')
                    if h in seen:continue
                    seen.add(h)
                    if workers==1:uploaded+=replica.ensure('blocks/'+h,data)
                    else:
                        pending.append(pool.submit(replica.ensure,'blocks/'+h,data))
                        if len(pending)==workers:
                            uploaded+=sum(job.result() for job in pending);pending.clear()
                uploaded+=sum(job.result() for job in pending)
                if f.read(1):raise ReplicationError('Local object grew')
            after=os.fstat(fd)
            if (after.st_mtime_ns,after.st_size)!=(before.st_mtime_ns,before.st_size):raise ReplicationError('Local object changed')
        finally:os.close(fd)
        # The manifest is the last publication step for each replica.
        replica.ensure('manifests/'+sha+'.json',raw)
        receipts.append({'root':replica.root,'uploaded_blocks':uploaded,'status':'VERIFIED_READBACK'})
    return {'sha256':sha,'manifest_sha256':digest(raw),'size_bytes':m['size_bytes'],'replicas':receipts}


def _fetch(replicas,key,limit,expected,exact=None):
    for replica in replicas:
        try:
            data=replica.read(key,limit)
            if (exact is None or len(data)==exact) and digest(data)==expected:return data
        except ReplicationError:
            continue
    raise ReplicationError('No valid replica for '+key)


def _decode(raw,sha):
    try:
        m=json.loads(raw)
        # Bound before invoking the general-purpose Merkle validator.
        if not isinstance(m,dict) or type(m.get('size_bytes')) is not int or not 0<=m['size_bytes']<=MAX_OBJECT or m.get('chunk_size')!=CHUNK:
            raise ReplicationError('Invalid replication manifest bounds')
        validate_manifest(m)
        if m['sha256']!=sha or m['filename']!=sha or encode(m)!=raw:raise ReplicationError('Manifest identity/canonical encoding mismatch')
        return m
    except (ValueError,TypeError,KeyError,RecursionError,OverflowError) as exc:
        raise ReplicationError('Invalid pinned manifest') from exc


def pull(store:ArtifactStore,sha,manifest_sha,replicas,*,workers=1,expected_size=None):
    _workers(workers)
    if expected_size is not None and (type(expected_size) is not int or not 0<=expected_size<=MAX_OBJECT):
        raise ReplicationError('Invalid expected artifact size')
    _replicas(replicas);_check_digest(sha);_check_digest(manifest_sha)
    target=store._path(sha)
    if target.exists() or target.is_symlink():
        m=_manifest(store,sha)
        if digest(encode(m))!=manifest_sha:raise ReplicationError('Local manifest pin mismatch')
        if expected_size is not None and m['size_bytes']!=expected_size:raise ReplicationError('Receipt artifact size mismatch')
        return {'status':'ALREADY_PRESENT','sha256':sha,'copied_chunks':0,'reused_chunks':len(m['chunks'])}
    m=_decode(_fetch(replicas,'manifests/'+sha+'.json',MAX_MANIFEST,manifest_sha),sha)
    if expected_size is not None and m['size_bytes']!=expected_size:raise ReplicationError('Receipt artifact size mismatch')
    staging=store.root/'replication';staging.mkdir(mode=0o700,exist_ok=True);_private_dir(staging)
    # Outer lock covers staging publication AND cleanup, including concurrent pulls.
    lock=os.open(staging/(sha+'.lock'),os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        st=os.fstat(lock)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_nlink!=1 or st.st_mode&0o077:
            raise ReplicationError('Unsafe transfer lock')
        fcntl.flock(lock,fcntl.LOCK_EX)
        if target.exists() or target.is_symlink():
            existing=_manifest(store,sha)
            if digest(encode(existing))!=manifest_sha:raise ReplicationError('Local manifest pin mismatch')
            if expected_size is not None and existing['size_bytes']!=expected_size:raise ReplicationError('Receipt artifact size mismatch')
            return {'status':'ALREADY_PRESENT','sha256':sha,'copied_chunks':0,'reused_chunks':len(m['chunks'])}
        dest=staging/sha
        def reader(offset,length):
            h=m['chunks'][offset//CHUNK]
            return _fetch(replicas,'blocks/'+h,length,h,exact=length)
        result=stage_from_reader(dest,m,reader,workers=workers)
        # Same filesystem, no second copy of the complete artifact.
        try:os.link(dest,target,follow_symlinks=False)
        except FileExistsError:store.verify(sha)
        _sync_directory(store.objects);store.verify(sha)
        dest.unlink();_sync_directory(staging)
        return {**result,'status':'REPLICATED'}
    finally:os.close(lock)


def repair_missing(sha, manifest_sha, replicas, *, expected_size=None):
    """Fill missing remote CAS objects from a receipt-pinned healthy replica.

    Existing corrupt objects are never deleted or overwritten. A replica with
    corrupt bytes remains BLOCKED and requires an operator-controlled repair
    procedure outside this API.
    """
    _replicas(replicas)
    _check_digest(sha)
    _check_digest(manifest_sha)
    if expected_size is not None and (
        type(expected_size) is not int or not 0 <= expected_size <= MAX_OBJECT
    ):
        raise ReplicationError('Invalid expected artifact size')

    raw = _fetch(replicas, 'manifests/' + sha + '.json', MAX_MANIFEST, manifest_sha)
    manifest = _decode(raw, sha)
    if expected_size is not None and manifest['size_bytes'] != expected_size:
        raise ReplicationError('Receipt artifact size mismatch')

    results = []
    for replica in replicas:
        repaired = []
        issues = []
        for index, block_hash in enumerate(manifest['chunks']):
            length = min(CHUNK, manifest['size_bytes'] - index * CHUNK)
            key = 'blocks/' + block_hash
            try:
                current = replica.read(key, length)
            except Missing:
                try:
                    data = _fetch(replicas, key, length, block_hash, exact=length)
                    replica.ensure(key, data)
                except ReplicationError:
                    issues.append({'key': key, 'status': 'REPAIR_SOURCE_OR_WRITE_UNAVAILABLE'})
                else:
                    repaired.append(key)
            except ReplicationError:
                issues.append({'key': key, 'status': 'READ_FAILED'})
            else:
                if len(current) != length or digest(current) != block_hash:
                    issues.append({'key': key, 'status': 'CORRUPT_NOT_OVERWRITTEN'})

        manifest_key = 'manifests/' + sha + '.json'
        if not issues:
            try:
                current_manifest = replica.read(manifest_key, MAX_MANIFEST)
            except Missing:
                try:
                    replica.ensure(manifest_key, raw)
                except ReplicationError:
                    issues.append({'key': manifest_key, 'status': 'MANIFEST_REPAIR_FAILED'})
                else:
                    repaired.append(manifest_key)
            except ReplicationError:
                issues.append({'key': manifest_key, 'status': 'MANIFEST_READ_FAILED'})
            else:
                if current_manifest != raw:
                    issues.append({'key': manifest_key, 'status': 'CORRUPT_MANIFEST_NOT_OVERWRITTEN'})

        status = 'BLOCKED' if issues else ('REPAIRED' if repaired else 'HEALTHY')
        results.append({
            'root': replica.root,
            'status': status,
            'repaired_objects': repaired,
            'issues': issues,
        })

    return {
        'sha256': sha,
        'manifest_sha256': manifest_sha,
        'status': 'BLOCKED' if any(item['status'] == 'BLOCKED' for item in results) else 'VERIFIED',
        'replicas': results,
    }


def plan_gc(replicas, retained_receipts, *, retention_set_complete=False,
            max_inventory_bytes=64*1024*1024, max_inventory_entries=250_000,
            max_candidates=100_000):
    """Produce a read-only mark/sweep inventory. This function never deletes.

    retained_receipts must contain payloads returned by verify_receipt after
    independent public-key pin validation. The operator must explicitly attest
    that the supplied receipt set is complete. Any unavailable/missing/corrupt
    object referenced by a receipt blocks candidate generation for that root.
    """
    _replicas(replicas)
    if retention_set_complete is not True:
        raise ReplicationError('Complete retention receipt set must be explicitly confirmed')
    if not isinstance(retained_receipts,list) or not 1<=len(retained_receipts)<=10_000:
        raise ReplicationError('GC plan requires 1..10000 verified retention receipts')
    if type(max_candidates) is not int or not 1<=max_candidates<=100_000:
        raise ReplicationError('Invalid GC candidate output bound')

    records={}
    for receipt in retained_receipts:
        if not isinstance(receipt,dict):
            raise ReplicationError('Invalid verified retention receipt')
        sha=receipt.get('artifact_sha256')
        manifest_sha=receipt.get('manifest_sha256')
        size=receipt.get('size_bytes')
        rows=receipt.get('replicas')
        _check_digest(sha)
        _check_digest(manifest_sha)
        if type(size) is not int or not 0<=size<=MAX_OBJECT:
            raise ReplicationError('Invalid retained artifact size')
        if not isinstance(rows,list) or not 1<=len(rows)<=8:
            raise ReplicationError('Invalid retained receipt replica list')
        roots=set()
        for row in rows:
            if not isinstance(row,dict) or set(row)!={'root','uploaded_blocks','status'}:
                raise ReplicationError('Invalid retained receipt replica entry')
            root=row['root']
            if not isinstance(root,str) or len(root)>512 or not ROOT.fullmatch(root):
                raise ReplicationError('Invalid retained receipt remote root')
            if type(row['uploaded_blocks']) is not int or row['uploaded_blocks']<0:
                raise ReplicationError('Invalid retained receipt upload count')
            if row['status']!='VERIFIED_READBACK' or root in roots:
                raise ReplicationError('Retained receipt contains an unverified/duplicate replica')
            roots.add(root)
        old=records.get(sha)
        if old is not None:
            if old['manifest_sha256']!=manifest_sha or old['size_bytes']!=size:
                raise ReplicationError('Conflicting retention receipts for one artifact')
            old['roots'].update(roots)
        else:
            records[sha]={
                'artifact_sha256':sha,
                'manifest_sha256':manifest_sha,
                'size_bytes':size,
                'roots':roots,
            }

    selected={replica.root for replica in replicas}
    represented=set().union(*(record['roots'] for record in records.values()))
    if represented!=selected:
        raise ReplicationError('Selected remotes must exactly match the retained signed receipt set')

    manifests={}
    for sha,record in records.items():
        raw=_fetch(
            replicas,'manifests/'+sha+'.json',MAX_MANIFEST,
            record['manifest_sha256'],
        )
        manifest=_decode(raw,sha)
        if manifest['size_bytes']!=record['size_bytes']:
            raise ReplicationError('Retained receipt size does not match pinned manifest')
        manifests[sha]=(raw,manifest)

    results=[]
    for replica in replicas:
        live_keys=set()
        expected_objects={}
        for sha,record in records.items():
            if replica.root not in record['roots']:
                continue
            raw,manifest=manifests[sha]
            manifest_key='manifests/'+sha+'.json'
            live_keys.add(manifest_key)
            for index,block_hash in enumerate(manifest['chunks']):
                length=min(CHUNK,manifest['size_bytes']-index*CHUNK)
                prior=expected_objects.get(block_hash)
                if prior is not None and prior!=length:
                    raise ReplicationError('Conflicting live block lengths')
                expected_objects[block_hash]=length
                live_keys.add('blocks/'+block_hash)

        issues=[]
        # Validate all live objects on this replica before classifying any
        # unreferenced object as a candidate.
        for sha,record in records.items():
            if replica.root not in record['roots']:
                continue
            key='manifests/'+sha+'.json'
            raw,_=manifests[sha]
            try:
                current=replica.read(key,MAX_MANIFEST)
            except ReplicationError:
                issues.append({'key':key,'status':'LIVE_MANIFEST_UNAVAILABLE'})
            else:
                if current!=raw:
                    issues.append({'key':key,'status':'LIVE_MANIFEST_MISMATCH'})
        for block_hash,length in sorted(expected_objects.items()):
            key='blocks/'+block_hash
            try:
                current=replica.read(key,length)
            except ReplicationError:
                issues.append({'key':key,'status':'LIVE_BLOCK_UNAVAILABLE'})
            else:
                if len(current)!=length or digest(current)!=block_hash:
                    issues.append({'key':key,'status':'LIVE_BLOCK_MISMATCH'})

        try:
            inventory=replica.list_keys(
                max_bytes=max_inventory_bytes,
                max_entries=max_inventory_entries,
            )
        except ReplicationError as exc:
            issues.append({'key':'*','status':'INVENTORY_UNAVAILABLE'})
            inventory=[]
            inventory_error=str(exc)
        else:
            inventory_error=None

        candidates=[]
        candidate_count=0
        if not issues:
            for key in inventory:
                if key not in live_keys:
                    candidate_count+=1
                    if len(candidates)<max_candidates:
                        candidates.append(key)

        results.append({
            'root':replica.root,
            'status':'BLOCKED' if issues else 'PLAN_ONLY',
            'retained_artifacts':sum(replica.root in r['roots'] for r in records.values()),
            'inventory_objects':len(inventory),
            'live_objects':len(live_keys),
            'candidate_objects':candidate_count if not issues else 0,
            'candidate_list_truncated':candidate_count>len(candidates),
            'candidates':candidates if not issues else [],
            'issues':issues,
            'inventory_error':inventory_error,
            'delete_performed':False,
        })

    return {
        'schema':'omega.atlas.replication-gc-plan.v1',
        'status':'BLOCKED' if any(r['status']=='BLOCKED' for r in results) else 'PLAN_ONLY',
        'retained_receipts':len(records),
        'complete_retention_set_confirmed':True,
        'replicas':results,
        'delete_performed':False,
        'apply_supported':False,
        'note':'Read-only inventory and mark/sweep plan. No remote object is deleted or modified.',
    }
