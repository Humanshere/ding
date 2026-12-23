import argparse
import hashlib
import os
import zstandard
import json



# Creates an empty repo folder and objects subfolder
def init_repo(args):
    try:
        os.mkdir(".ding")
        object_dir=os.path.join(".ding","objects")
        os.mkdir(object_dir)
        refs_dir=os.path.join(".ding","refs")
        os.mkdir(refs_dir)
        heads_dir=os.path.join(refs_dir,"heads")
        os.mkdir(heads_dir)
        HEAD_pointer=os.path.join(".ding","HEAD")
        with open(HEAD_pointer,"w") as head:
            head.write("ref: refs/heads/main")
        print(".ding created!")
    except FileExistsError:
        print("Directory already exists.")

def find_repo(cwd):
    repo=os.path.join(cwd,".ding")
    parent=os.path.dirname(cwd)
    if os.path.isdir(repo):
        return repo
    if parent==cwd:
        return None

    return find_repo(parent)

def hash_content(content):
    cwd=os.getcwd()
    repo_dir=find_repo(cwd)
    if repo_dir is not None:
        object_dir=os.path.join(repo_dir,"objects")
    else:
        print("initialize repo first")
        return

    hash=hashlib.sha1(content).hexdigest()
    hash_file=os.path.join(object_dir,hash)
    if os.path.exists(hash_file):
        return hash
    compressed=zstandard.compress(content)

    with open(hash_file,"wb") as out:
        out.write(compressed)

    print(hash)
    return hash

def hash_object(args):
    hash_content(args.content.encode("utf-8"))

def add_file(args):
    with open(args.filename,'rb')as inp:
            content=inp.read()

    cwd=os.getcwd()
    repo_dir=find_repo(cwd)
    if repo_dir is not None:
        index_file=os.path.join(repo_dir,"index.json")
    else:
        print("initialize repo first")
        return

    hash=hash_content(content)

    index_content={}

    if(os.path.exists(index_file)):
        with open(index_file,"r") as inf:
            index_content=json.load(inf)

    repo_base=os.path.dirname(repo_dir)
    filepath=os.path.relpath(os.path.join(cwd,args.filename), start=repo_base)
    index_content[filepath]=hash

    with open(index_file,"w",encoding="utf-8") as inf:
        json.dump(index_content,inf,indent=4)

def commit_changes(args):
    cwd=os.getcwd()
    repo_dir=find_repo(cwd)
    if repo_dir is not None:
        index_file=os.path.join(repo_dir,"index.json")
    else:
        print("initialize repo first")
        return

    HEAD_pointer=os.path.join(repo_dir,"HEAD")
    with open(HEAD_pointer,"r") as head:
        branch=head.read()

    branch_file=os.path.join(repo_dir,branch[5:])

    parent_commit=None
    if(os.path.exists(branch_file)):
        with open(branch_file,'r') as bf:
            parent_commit=bf.read()
    if not os.path.exists(index_file):
        print("stage files first!")
        return

    with open(index_file,"rb") as inf:
        index_content=inf.read()


    hash=hashlib.sha1(index_content).hexdigest()
    object_dir=os.path.join(repo_dir,"objects")
    hash_file=os.path.join(object_dir,hash)
    if os.path.exists(hash_file):
        print("Nothing staged to commit")
        return
    else:
        hash=hash_content(index_content)

    if parent_commit:
        commit="parent "+ parent_commit+'\n' +args.message+'\n'+hash
    else:
        commit=args.message+'\n'+hash
    commit_hash=hash_content(commit.encode("utf-8"))

    if commit_hash is not None:
        with open(branch_file,'w') as bf:
            bf.write(commit_hash)

parser=argparse.ArgumentParser(description='A simple vcs project')
subparsers=parser.add_subparsers(dest="command",help='Available commands')

init_parser=subparsers.add_parser("init",help='Initialize the repo')
init_parser.set_defaults(func=init_repo)

add_parser=subparsers.add_parser("add",help='add a file to objects')
add_parser.add_argument('filename', type=str,help='Name of the file to be added')
add_parser.set_defaults(func=add_file)

commit_parser=subparsers.add_parser("commit",help='commit changes')
commit_parser.add_argument('message', type=str,help='message to go with commit')
commit_parser.set_defaults(func=commit_changes)

hash_object_parser=subparsers.add_parser("hash-object",help='hash content to objects')
hash_object_parser.add_argument('content', type=str,help='content to be added')
hash_object_parser.set_defaults(func=hash_object)

args=parser.parse_args()

if hasattr(args,'func'):
    args.func(args)
