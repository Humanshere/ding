import argparse
from datetime import datetime
import hashlib
import os
import compression.zstd as zstd
import json

cwd=os.getcwd()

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
        with open(main_branch,'w'):pass
        HEAD_pointer=os.path.join(".ding","HEAD")
        with open(HEAD_pointer,"w") as head:
            head.write("ref: refs/heads/main")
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
    repo_dir=find_repo(cwd)
    if repo_dir is not None:
        object_dir=os.path.join(repo_dir,"objects")
    else:
        print("initialize repo first")
        return

    hash=hashlib.sha1(content).hexdigest()
    hash_file=os.path.join(object_dir,hash)
    if os.path.exists(hash_file):
        print(hash)
        return hash
    compressed=zstd.compress(content)

    with open(hash_file,"wb") as out:
        out.write(compressed)

    print(hash)
    return hash

#cli wrapper for hash content
def hash_object(args):
    hash_content(args.content.encode("utf-8"))

#hash file and add to index
def add_file(args):
    repo_dir=find_repo(cwd)
    if repo_dir is None:
        print("initialize repo first")
        return
    index_file=os.path.join(repo_dir,"index.json")
    repo_root=os.path.dirname(repo_dir)
    if not is_ancestor(repo_root,args.filename) or is_ancestor(repo_dir,args.filename) or os.path.abspath(args.filename)==os.path.abspath(repo_dir):
        print("file outside repo")
        return
    if not os.path.isfile(args.filename):
        print("file does not exist or is a directory")
        return

    with open(args.filename,'rb')as inp:
            content=inp.read()
    hash=hash_content(content)

    #load index and add/update it with relative path
    index_content={}

    if(os.path.exists(index_file)):
        with open(index_file,"r") as inf:
            index_content=json.load(inf)

    filepath=os.path.relpath(os.path.abspath(args.filename), start=repo_root)
    index_content[filepath]=hash

    with open(index_file,"w",encoding="utf-8") as inf:
        json.dump(index_content,inf,indent=4,sort_keys=True)

#create a commit(hash the index and hash a pointer to that index in head branch)
def commit_changes(args):
    repo_dir=find_repo(cwd)
    if repo_dir is not None:
        index_file=os.path.join(repo_dir,"index.json")
    else:
        print("initialize repo first")
        return

    #get parent commit of head branch
    HEAD_pointer=os.path.join(repo_dir,"HEAD")
    with open(HEAD_pointer,"r") as head:
        branch=head.read().strip()

    branch_file=os.path.join(repo_dir,branch[5:])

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
    if parent_commit:
        commit = {
            "author": "To be implemented",
            "parent": [parent_commit],
            "message": args.message,
            "time": datetime.now().isoformat(),
            "tree": tree_hash,
        }
    else:
        commit = {
            "author": "To be implemented",
            "parent": [],
            "message": args.message,
            "time": datetime.now().isoformat(),
            "tree": tree_hash
        }

    commit_hash = hash_content(
        json.dumps(commit, sort_keys=True).encode("utf-8")
    )

    if commit_hash is not None:
        with open(branch_file,'w') as bf:
            bf.write(commit_hash)

#decompress and return content of hash if exists
def fetch_content(hash):
    if not hash:
        return None

    repo_dir=find_repo(cwd)
    if repo_dir is not None:
        object_dir=os.path.join(repo_dir,"objects")
    else:
        print("initialize repo first")
        return

    filename=os.path.join(object_dir,hash)

    if not os.path.isfile(filename):
        print("Object does not exist")
        return None
    with open(filename,'rb') as f:
        compressed=f.read()

    content=zstd.decompress(compressed)

    return content

#cli wrapper for fetch content
def cat_file(args):
    content=fetch_content(args.hash)
    if content is not None:
        print(content.decode('utf-8', errors='replace'))

#creates a branch
def branch(args):
    repo_dir=find_repo(cwd)
    if repo_dir is None:
        print("initialize repo first")
        return
    HEAD_pointer=os.path.join(repo_dir,"HEAD")
    with open(HEAD_pointer,"r") as head:
        curr_branch=head.read().strip()[5:]

    refs_dir=os.path.join(repo_dir,"refs")
    heads_dir=os.path.join(refs_dir,"heads")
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
    with open(branch_file,'w') as bf:
        bf.write(commit_hash)

def checkout(args):
    repo_dir=find_repo(cwd)
    if repo_dir is None:
        print("initialize repo first")
        return

    refs_dir=os.path.join(repo_dir,"refs")
    heads_dir=os.path.join(refs_dir,"heads")
    target_branch_file=os.path.join(heads_dir,args.branch_name)
    if not os.path.exists(target_branch_file):
        print("branch does not exist")
        return
    HEAD_pointer=os.path.join(repo_dir,"HEAD")
    with open(HEAD_pointer,'r') as head:
        curr_branch=head.read().strip()
    if curr_branch=="ref: refs/heads/"+args.branch_name:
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
    index_content=fetch_content(tree_hash)

    if not index_content:
        return

    index_content=json.loads(index_content.decode('utf-8'))
    repo_root=os.path.dirname(repo_dir)

    curr_branch_file=os.path.join(repo_dir,curr_branch[5:])

    parent_commit=None
    if(os.path.exists(curr_branch_file)):
        with open(curr_branch_file,'r') as bf:
            parent_commit=bf.read().strip()

    current_index_content={}
    tracked_current=[]
    if parent_commit:
        p_content = fetch_content(parent_commit)
        if p_content is not None:
            p_commit = json.loads(p_content.decode("utf-8"))
            p_index = p_commit["tree"]
            fetched_index=fetch_content(p_index)
            if fetched_index is not None:
                current_index_content=json.loads(fetched_index.decode("utf-8"))
                tracked_current=current_index_content.keys()

    realtime_index_content = list_files_scandir(repo_root, repo_dir=repo_dir, repo_root=repo_root)
    realtime_current=realtime_index_content.keys()
    tracked_target=index_content.keys()

    index_file = os.path.join(repo_dir, "index.json")

    if os.path.exists(index_file):
        with open(index_file, "r") as f:
            staged_index = json.load(f)

        if staged_index != current_index_content:
            print("Staged changes present. Commit or discard them first.")
            return

    union = list(set().union(tracked_current, realtime_current, tracked_target))

    for filename in union:
        if (filename in realtime_current) and (filename in tracked_current) and (filename in tracked_target) and (realtime_index_content[filename]!=current_index_content[filename]) and (index_content[filename]!=current_index_content[filename]):
            print("uncommited changes in "+ filename)
            return
        if (filename in realtime_current) and (filename in tracked_current) and (filename not in tracked_target) and (realtime_index_content[filename]!=current_index_content[filename]):
            print("uncommited changes in "+ filename)
            return
        if (filename in realtime_current) and (filename not in tracked_current) and (filename in tracked_target) and (realtime_index_content[filename]!=index_content[filename]):
            print("uncommited changes in "+ filename)
            return
        if (filename not in realtime_current and filename in tracked_current and filename in tracked_target and current_index_content[filename] != index_content[filename]):
            print("uncommited deletion in " + filename)
            return

    for filename in union:
        if (filename in realtime_current) and (filename in tracked_current) and (filename in tracked_target) and (realtime_index_content[filename]==current_index_content[filename]):
            file_hash=index_content[filename]
            if file_hash==realtime_index_content[filename]:
                continue
            file_content=fetch_content(file_hash)
            if file_content is None:
                return
            filepath=os.path.join(repo_root,filename)
            file_parent=os.path.dirname(filepath)
            os.makedirs(file_parent,exist_ok=True)
            with open(filepath,'wb') as f:
                f.write(file_content)
        if (filename in realtime_current) and (filename in tracked_current) and (filename not in tracked_target) and (realtime_index_content[filename]==current_index_content[filename]):
            os.remove(os.path.join(repo_root,filename))
        if ((filename not in realtime_current) and (filename not in tracked_current) and (filename in tracked_target)):
            file_hash=index_content[filename]
            file_content=fetch_content(file_hash)
            if file_content is None:
                return
            filepath=os.path.join(repo_root,filename)
            file_parent=os.path.dirname(filepath)
            os.makedirs(file_parent,exist_ok=True)
            with open(filepath,'wb') as f:
                f.write(file_content)



    with open(index_file,"w",encoding="utf-8") as inf:
        json.dump(index_content,inf,indent=4,sort_keys=True)

    with open(HEAD_pointer,"w") as head:
        head.write("ref: refs/heads/"+args.branch_name)

def log(args):
    repo_dir=find_repo(cwd)
    if repo_dir is None:
        print("initialize repo first")
        return
    HEAD_pointer=os.path.join(repo_dir,"HEAD")
    with open(HEAD_pointer,'r')as head:
        branch_file=head.read()[5:]

    branch_file=os.path.join(repo_dir,branch_file)

    with open(branch_file, 'r') as bf:
        parent_commit=[bf.read()]

    if not parent_commit:
        print("No commits yet")

    while parent_commit:
        for p in parent_commit:
            commit_content=fetch_content(p)

            if commit_content is None:
                return

            commit_content=json.loads(commit_content.decode())
            # for key in commit_content:
            for entry in commit_content:
                print(entry+" : ",end='')
                print(commit_content[entry])
            print()
            parent_commit=commit_content["parent"]


def list_files_scandir(path='.', repo_dir=None, repo_root=None):
    if repo_dir is None:
        repo_dir=find_repo(os.getcwd())
        if repo_dir is None:
            return {}
    if repo_root is None:
        repo_root=os.path.dirname(repo_dir)
    files={}
    with os.scandir(path) as entries:
        for entry in entries:
            if entry.is_file(follow_symlinks=False):
                with open(entry,'rb')as en:
                    hash=hashlib.sha1(en.read()).hexdigest()
                files[os.path.relpath(entry, repo_root)]=hash
            elif entry.is_dir(follow_symlinks=False) and os.path.abspath(entry.path) != os.path.abspath(repo_dir):
                files|=(list_files_scandir(entry.path, repo_dir=repo_dir, repo_root=repo_root))
    return files

def is_ancestor(parent, child):
    parent = os.path.abspath(parent)
    child = os.path.abspath(child)

    return os.path.commonpath([parent, child]) == parent and parent != child

#cli parser
parser=argparse.ArgumentParser(description='A simple vcs project')
subparsers=parser.add_subparsers(dest="command",help='Available commands')

init_parser=subparsers.add_parser("init",help='Initialize the repo')
init_parser.set_defaults(func=init_repo)

add_parser=subparsers.add_parser("add",help='add a file to objects')
add_parser.add_argument('filename', type=str,help='Name of the file to be added')
add_parser.set_defaults(func=add_file)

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


args=parser.parse_args()

if hasattr(args,'func'):
    args.func(args)
