import argparse
from collections import deque
from datetime import datetime
import hashlib
import os
import compression.zstd as zstd
import json
import sys
import tempfile
import time
from contextlib import contextmanager

if os.name == "nt":
    import msvcrt
else:
    import fcntl

cwd=os.getcwd()

@contextmanager
def repo_lock(repo_dir):
    lock_path = os.path.join(repo_dir, "repo.lock")

    with open(lock_path, "a+b") as f:

        if os.name == "nt":
            # Windows: lock the first byte of the file
            f.seek(0, os.SEEK_END)
            if f.tell() == 0:
                f.write(b"\0")
                f.flush()

            # Wait until the lock becomes available
            while True:
                try:
                    f.seek(0)
                    msvcrt.locking(
                        f.fileno(),
                        msvcrt.LK_NBLCK,
                        1
                    )
                    break
                except OSError:
                    time.sleep(0.1)

            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(
                    f.fileno(),
                    msvcrt.LK_UNLCK,
                    1
                )

        else:
            # Linux/macOS
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)

            try:
                yield
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)

def write_index(index_path,content):
    with open(index_path+".tmp", "w", encoding="utf-8") as f:
        json.dump(content,f,indent=4,sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(index_path+".tmp",index_path)

def write_binary(repo_path,content):
    with open(repo_path+".tmp", "wb") as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    os.replace(repo_path+".tmp",repo_path)

def write_text(repo_path,content):
    with open(repo_path+".tmp", "w") as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    os.replace(repo_path+".tmp",repo_path)

def to_repo_path(repo_root, cli_path):
    """Convert a CLI/OS path to a repo-root-relative path with forward slashes."""
    rel=os.path.relpath(os.path.abspath(cli_path), start=repo_root)
    return rel.replace(os.sep, "/")

def to_os_path(repo_root, repo_path):
    """Convert a repo-root-relative forward-slash path to an OS path."""
    if repo_path==".":
        return repo_root
    return os.path.join(repo_root, *repo_path.split("/"))

def require_repo():
    """Return the .ding directory or print an error and return None."""
    repo_dir=find_repo(cwd)
    if repo_dir is None:
        print("initialize repo first")
    return repo_dir

def get_head_branch(repo_dir):
    """Return the stripped ref path stored in HEAD (e.g. 'refs/heads/main')."""
    with open(os.path.join(repo_dir,"HEAD"),"r") as head:
        return head.read().strip()[5:]

# Creates an empty repo folder and subfolders
def init_repo(args):
    try:
        os.mkdir(".ding")
        object_dir=os.path.join(".ding","objects")
        os.mkdir(object_dir)
        refs_dir=os.path.join(".ding","refs")
        os.mkdir(refs_dir)
        heads_dir=os.path.join(refs_dir,"heads")
        os.mkdir(heads_dir)
        main_branch=os.path.join(heads_dir,"main")
        index_file=os.path.join(".ding","index.json")
        write_index(index_file,{})
        with open(main_branch,'w'):pass
        HEAD_pointer=os.path.join(".ding","HEAD")
        write_text(HEAD_pointer,"ref: refs/heads/main")
        print(".ding created!")
    except FileExistsError:
        print("Directory already exists.")

#recursively finds .ding
def find_repo(cwd):
    repo=os.path.join(cwd,".ding")
    parent=os.path.dirname(cwd)
    if os.path.isdir(repo):
        return repo
    if parent==cwd:
        return None

    return find_repo(parent)
#stores whatever is passed as an object
def hash_content(content):
    repo_dir=require_repo()
    if repo_dir is None:
        return
    object_dir=os.path.join(repo_dir,"objects")

    hash=hashlib.sha1(content).hexdigest()
    hash_file=os.path.join(object_dir,hash)
    if os.path.exists(hash_file):
        return hash
    compressed=zstd.compress(content)
    write_binary(hash_file,compressed)
    return hash

#cli wrapper for hash content
def hash_object(args):
    print(hash_content(args.content.encode("utf-8")))

#hash file and add to index (expects repo-root-relative forward-slash path)
def add_file(repo_path):
    repo_dir=require_repo()
    if repo_dir is None:
        return
    index_file=os.path.join(repo_dir,"index.json")
    repo_root=os.path.dirname(repo_dir)

    object_dir=os.path.join(repo_dir,"objects")

    #load index and add/update it with repo-root-relative path
    index_content={}

    with open(index_file,"r") as inf:
        index_content=json.load(inf)

    for file in repo_path:
        hasher = hashlib.sha1()
        temp_path = None
        try:
            with open(to_os_path(repo_root, file), 'rb') as inp:
                with tempfile.NamedTemporaryFile(dir=object_dir, delete=False) as temp:
                    temp_path = temp.name
                    compressor = zstd.ZstdCompressor()
                    while True:
                        chunk = inp.read(4096)
                        if not chunk:
                            break
                        hasher.update(chunk)
                        compressed_chunk = compressor.compress(chunk)
                        if compressed_chunk:
                            temp.write(compressed_chunk)
                    final_chunk = compressor.flush()
                    if final_chunk:
                        temp.write(final_chunk)
                    temp.flush()
                    os.fsync(temp.fileno())

            file_hash = hasher.hexdigest()
            hash_file = os.path.join(object_dir, file_hash)

            if os.path.exists(hash_file):
                os.remove(temp_path)
            else:
                os.replace(temp_path, hash_file)
            temp_path = None
        except Exception:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
            raise

        index_content[file] = file_hash

    write_index(index_file,index_content)

def add_folder(repo_path):
    repo_dir=require_repo()
    if repo_dir is None:
        return
    repo_root=os.path.dirname(repo_dir)
    files = list_files_scandir(to_os_path(repo_root, repo_path), repo_dir=repo_dir, repo_root=repo_root)
    add_file(files)

    index_file=os.path.join(repo_dir,"index.json")
    with open(index_file,"r") as inf:
        index_content=json.load(inf)

    deletion=[]
    for entry in index_content:
        if entry not in files and is_ancestor(repo_path,entry):
            deletion.append(entry)

    for entry in deletion:
        index_content.pop(entry)

    write_index(index_file,index_content)

def add(args):
    repo_dir=require_repo()
    if repo_dir is None:
        return
    repo_root=os.path.dirname(repo_dir)
    repo_path=to_repo_path(repo_root, args.filename)
    if repo_path == ".." or repo_path.startswith("../") or is_ancestor(".ding", repo_path):
        print("file or directory outside repo")
        return
    index_file=os.path.join(repo_dir,"index.json")
    with open(index_file,"r") as inf:
        index_content=json.load(inf)
    if os.path.isfile(args.filename):
        add_file([repo_path])
    elif os.path.isdir(args.filename):
        add_folder(repo_path)
    elif any(is_ancestor(repo_path, entry) for entry in index_content):
        deletion=[]
        for entry in index_content:
            if is_ancestor(repo_path, entry):
                deletion.append(entry)
        for entry in deletion:
            index_content.pop(entry)
        write_index(index_file,index_content)


    else:
        print("file does not exist")
        return

#create a commit(hash the index and hash a pointer to that index in head branch)
def commit_changes(args):
    repo_dir=require_repo()
    if repo_dir is None:
        return
    index_file=os.path.join(repo_dir,"index.json")

    #get parent commit of head branch
    branch_file=os.path.join(repo_dir,get_head_branch(repo_dir))

    parent_commit=None
    if(os.path.exists(branch_file)):
        with open(branch_file,'r') as bf:
            parent_commit=bf.read().strip()

    if not os.path.exists(index_file):
        print("stage files first!")
        return

    with open(index_file,"rb") as inf:
        index_content=inf.read()

    #hash current index and check if any changes stages
    tree_hash = hash_content(index_content)
    p_content = None

    if parent_commit:
        p_content = fetch_content(parent_commit)
        if p_content is not None:
            p_commit = json.loads(p_content.decode("utf-8"))
            p_index = p_commit["tree"]
            if tree_hash==p_index:
                print("Nothing staged!")
                return

    #hash commmit file and write it's hash in the head branch
    commit = {
        "author": "To be implemented",
        "parent": [parent_commit] if parent_commit else [],
        "message": args.message,
        "time": datetime.now().isoformat(),
        "tree": tree_hash,
    }

    commit_hash = hash_content(
        json.dumps(commit, sort_keys=True).encode("utf-8")
    )

    if commit_hash is not None:
        write_text(branch_file,commit_hash)

#decompress and return content of hash if exists
def fetch_content(hash):
    if not hash:
        return None

    repo_dir=require_repo()
    if repo_dir is None:
        return
    object_dir=os.path.join(repo_dir,"objects")

    filename=os.path.join(object_dir,hash)

    if not os.path.isfile(filename):
        print("Object does not exist")
        return None
    with open(filename,'rb') as f:
        compressed=f.read()

    return zstd.decompress(compressed)

#cli wrapper for fetch content
def cat_file(args):
    content=fetch_content(args.hash)
    if content is not None:
        print(content.decode('utf-8', errors='replace'))

def is_valid_branch_name(branch_name, heads_dir):
    """Reject empty names, leading slashes, '..' segments, or paths escaping heads_dir."""
    if not branch_name or branch_name.startswith(("/", "\\")):
        return False
    parts=branch_name.replace("\\","/").split("/")
    if any(part in ("", ".", "..") for part in parts):
        return False
    target=os.path.abspath(os.path.join(heads_dir,branch_name))
    heads_abs=os.path.abspath(heads_dir)
    return os.path.commonpath([heads_abs,target])==heads_abs and target!=heads_abs

def prune_empty_dirs(repo_root, filepath):
    """Remove empty parent directories up to (but not including) repo_root."""
    repo_root_abs=os.path.abspath(repo_root)
    parent=os.path.dirname(os.path.abspath(filepath))
    while parent!=repo_root_abs and os.path.commonpath([repo_root_abs,parent])==repo_root_abs:
        try:
            os.rmdir(parent)
        except OSError:
            break
        parent=os.path.dirname(parent)

#creates a branch
def branch(args):
    repo_dir=require_repo()
    if repo_dir is None:
        return
    curr_branch=get_head_branch(repo_dir)

    heads_dir=os.path.join(repo_dir,"refs","heads")
    if not is_valid_branch_name(args.branch_name, heads_dir):
        print("Invalid branch name")
        return
    branch_file=os.path.join(heads_dir,args.branch_name)
    if os.path.exists(branch_file):
        print("branch "+args.branch_name+" exists")
        return
    curr_branchfile=os.path.join(repo_dir,curr_branch)
    commit_hash=""
    if os.path.exists(curr_branchfile):
        with open(curr_branchfile,'r') as cb:
            commit_hash=cb.read().strip()
    if not commit_hash:
        print("Cannot create branch: no commits yet")
        return
    os.makedirs(os.path.dirname(branch_file),exist_ok=True)
    write_text(branch_file,commit_hash)

def checkout(args):
    repo_dir=require_repo()
    if repo_dir is None:
        return

    heads_dir=os.path.join(repo_dir,"refs","heads")
    if not is_valid_branch_name(args.branch_name, heads_dir):
        print("Invalid branch name")
        return
    target_branch_file=os.path.join(heads_dir,args.branch_name)
    if not os.path.exists(target_branch_file):
        print("branch does not exist")
        return
    curr_branch=get_head_branch(repo_dir)
    if curr_branch=="refs/heads/"+args.branch_name:
        print("Already on "+args.branch_name)
        return

    with open(target_branch_file,"r") as bf:
        commit_hash=bf.read().strip()

    if not commit_hash:
        print("Branch has no commits yet")
        return

    commit_content=fetch_content(commit_hash)
    if not commit_content:
        return

    commit=json.loads(commit_content.decode('utf-8'))
    tree_hash=commit["tree"]
    target_index=fetch_content(tree_hash)

    if not target_index:
        return

    target_index=json.loads(target_index.decode('utf-8'))
    repo_root=os.path.dirname(repo_dir)

    curr_branch_file=os.path.join(repo_dir,curr_branch)

    parent_commit=None
    if(os.path.exists(curr_branch_file)):
        with open(curr_branch_file,'r') as bf:
            parent_commit=bf.read().strip()

    tracked_index={}
    if parent_commit:
        p_content = fetch_content(parent_commit)
        if p_content is not None:
            p_commit = json.loads(p_content.decode("utf-8"))
            p_index = p_commit["tree"]
            fetched_index=fetch_content(p_index)
            if fetched_index is not None:
                tracked_index=json.loads(fetched_index.decode("utf-8"))

    realtime_index = list_files_scandir(repo_root, repo_dir=repo_dir, repo_root=repo_root)

    index_file = os.path.join(repo_dir, "index.json")

    if os.path.exists(index_file):
        with open(index_file, "r") as f:
            staged_index = json.load(f)

        if staged_index != tracked_index:
            print("Staged changes present. Commit or discard them first.")
            return

    union = list(set().union(tracked_index.keys(), realtime_index.keys(), target_index.keys()))

    for filename in union:
        if (filename in realtime_index) and (filename in tracked_index) and (filename in target_index) and (realtime_index[filename]!=tracked_index[filename]) and (target_index[filename]!=tracked_index[filename]):
            print("uncommited changes in "+ filename)
            return
        if (filename in realtime_index) and (filename in tracked_index) and (filename not in target_index) and (realtime_index[filename]!=tracked_index[filename]):
            print("uncommited changes in "+ filename)
            return
        if (filename in realtime_index) and (filename not in tracked_index) and (filename in target_index) and (realtime_index[filename]!=target_index[filename]):
            print("uncommited changes in "+ filename)
            return
        if (filename not in realtime_index and filename in tracked_index and filename in target_index and tracked_index[filename] != target_index[filename]):
            print("uncommited deletion in " + filename)
            return
        if (filename in realtime_index) and (filename not in tracked_index):
            for target_file in target_index:
                if (is_ancestor(filename,target_file) or is_ancestor(target_file,filename)):
                    print("uncommited changes in "+ filename)
                    return

    # Remove deleted files first (and prune empty dirs) so file/directory collisions don't fail on write
    for filename in union:
        if (filename in realtime_index) and (filename in tracked_index) and (filename not in target_index) and (realtime_index[filename]==tracked_index[filename]):
            filepath=to_os_path(repo_root,filename)
            os.remove(filepath)
            prune_empty_dirs(repo_root,filepath)

    for filename in union:
        if (filename in realtime_index) and (filename in tracked_index) and (filename in target_index) and (realtime_index[filename]==tracked_index[filename]):
            file_hash=target_index[filename]
            if file_hash==realtime_index[filename]:
                continue
            file_content=fetch_content(file_hash)
            if file_content is None:
                return
            filepath=to_os_path(repo_root,filename)
            file_parent=os.path.dirname(filepath)
            os.makedirs(file_parent,exist_ok=True)
            write_binary(filepath,file_content)
        if ((filename not in realtime_index) and (filename not in tracked_index) and (filename in target_index)):
            file_hash=target_index[filename]
            file_content=fetch_content(file_hash)
            if file_content is None:
                return
            filepath=to_os_path(repo_root,filename)
            file_parent=os.path.dirname(filepath)
            os.makedirs(file_parent,exist_ok=True)
            write_binary(filepath,file_content)




    write_index(index_file,target_index)

    write_text(os.path.join(repo_dir,"HEAD"),"ref: refs/heads/"+args.branch_name)

def log(args):
    repo_dir=require_repo()
    if repo_dir is None:
        return
    branch_file=os.path.join(repo_dir,get_head_branch(repo_dir))

    with open(branch_file, 'r') as bf:
        content=bf.read().strip()
        if content=='':
            parent_commit=[]
        else:
            parent_commit=[content]

    if not parent_commit:
        print("No commits yet")

    visited = set()
    q = deque(parent_commit)
    while q:
        p = q.popleft()
        if p in visited:
            continue
        visited.add(p)
        commit_content = fetch_content(p)
        if commit_content is None:
            return
        print(f"commit : {p}")
        commit_content = json.loads(commit_content.decode())
        for entry, val in commit_content.items():
            print(f"{entry} : {val}")
        print()
        for nbr in commit_content["parent"]:
            if nbr not in visited:
                q.append(nbr)



def status(args):
    repo_dir=require_repo()
    if repo_dir is None:
        return
    repo_root=os.path.dirname(repo_dir)
    branch_file=os.path.join(repo_dir,get_head_branch(repo_dir))

    parent_commit=None
    if(os.path.exists(branch_file)):
        with open(branch_file,'r') as bf:
            parent_commit=bf.read().strip()

    tracked_index={}
    if parent_commit:
        p_content = fetch_content(parent_commit)
        if p_content is not None:
            p_commit = json.loads(p_content.decode("utf-8"))
            p_index = p_commit["tree"]
            fetched_index=fetch_content(p_index)
            if fetched_index is not None:
                tracked_index=json.loads(fetched_index.decode("utf-8"))

    realtime_index = list_files_scandir(repo_root, repo_dir=repo_dir, repo_root=repo_root)

    index_file = os.path.join(repo_dir, "index.json")

    if os.path.exists(index_file):
        with open(index_file, "r") as f:
            staged_index = json.load(f)

        if staged_index != tracked_index:
            union = list(set().union(tracked_index.keys(), staged_index.keys()))
            print("Changes staged but not committed:")
            for filename in union:
                if ((filename in tracked_index) and (filename in staged_index) and (tracked_index[filename]!=staged_index[filename])):
                    print("[modified] "+filename)
                if (filename in tracked_index) and (filename not in staged_index):
                    print("[remove] "+filename)
                if (filename not in tracked_index) and (filename in staged_index):
                    print("[add] "+filename)

        if realtime_index!=staged_index:
            union = list(set().union(staged_index.keys(), realtime_index))
            print("Untracked changes:")
            for filename in union:
                if ((filename in staged_index) and (filename in realtime_index) and (staged_index[filename]!=realtime_index[filename])):
                    print("[modified] "+filename)
                if (filename in staged_index) and (filename not in realtime_index):
                    print("[remove] "+filename)
                if (filename not in staged_index) and (filename in realtime_index):
                    print("[add] "+filename)


def list_files_scandir(path='.', repo_dir=None, repo_root=None, ignore=None):
    if repo_dir is None:
        repo_dir=find_repo(os.getcwd())
        if repo_dir is None:
            return {}
    if repo_root is None:
        repo_root=os.path.dirname(repo_dir)
    if ignore is None and os.path.exists(os.path.join(repo_root,".dingignore")):
        with open(os.path.join(repo_root,".dingignore"),'r')as ig:
            ignore=[line.strip().replace("\\", "/").rstrip("/") for line in ig if line.strip()]
    files={}
    if ignore is None:
        ignore=[]
    with os.scandir(path) as entries:
        for entry in entries:
            rel_path=to_repo_path(repo_root, entry.path)
            if entry.is_file(follow_symlinks=False) and rel_path not in ignore:
                with open(entry,'rb')as en:
                    hash=hashlib.sha1(en.read()).hexdigest()
                files[rel_path]=hash
            elif entry.is_dir(follow_symlinks=False) and os.path.abspath(entry.path) != os.path.abspath(repo_dir) and rel_path not in ignore:
                files|=(list_files_scandir(entry.path, repo_dir=repo_dir, repo_root=repo_root,ignore=ignore))
    return files

def is_ancestor(parent, child):
    if parent == ".":
        return True

    return child == parent or child.startswith(parent + "/")

#cli parser
parser=argparse.ArgumentParser(description='A simple vcs project')
subparsers=parser.add_subparsers(dest="command",help='Available commands')

init_parser=subparsers.add_parser("init",help='Initialize the repo')
init_parser.set_defaults(func=init_repo)

add_parser=subparsers.add_parser("add",help='add a file to objects')
add_parser.add_argument('filename', type=str,help='Name of the file to be added')
add_parser.set_defaults(func=add)

commit_parser=subparsers.add_parser("commit",help='commit changes')
commit_parser.add_argument('-m','--message', type=str,required=True,help='message to go with commit')
commit_parser.set_defaults(func=commit_changes)

hash_object_parser=subparsers.add_parser("hash-object",help='hash content to objects')
hash_object_parser.add_argument('content', type=str,help='content to be added')
hash_object_parser.set_defaults(func=hash_object)

cat_file_parser=subparsers.add_parser("cat-file",help='print contents from hash')
cat_file_parser.add_argument('hash', type=str,help='hash for the content to fetch')
cat_file_parser.set_defaults(func=cat_file)

branch_parser=subparsers.add_parser("branch",help='create a branch')
branch_parser.add_argument('branch_name', type=str,help='name of the branch to be created')
branch_parser.set_defaults(func=branch)

checkout_parser=subparsers.add_parser("checkout",help='switch to a branch')
checkout_parser.add_argument('branch_name', type=str,help='branch to be switched to')
checkout_parser.set_defaults(func=checkout)

log_parser=subparsers.add_parser("log",help='show commit logs')
log_parser.set_defaults(func=log)

status_parser=subparsers.add_parser("status",help='shows working tree status')
status_parser.set_defaults(func=status)

args = parser.parse_args()

def run_command(args):
    if args.command == "init":
        args.func(args)
        return

    repo_dir = find_repo(cwd)

    if repo_dir is None:
        print("initialize repo first")
        return

    with repo_lock(repo_dir):
        args.func(args)


if hasattr(args, 'func'):
    run_command(args)
