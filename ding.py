import argparse
import hashlib
import os
import zstandard

def init_repo(args):
    try:
        os.mkdir(".ding")
        object_dir=os.path.join(".ding","objects")
        os.mkdir(object_dir)
        object_dir=os.path.join(".ding","objects")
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
    compressed=zstandard.compress(content)

    hash_file=os.path.join(object_dir,hash)
    with open(hash_file,"wb") as out:
        out.write(compressed)

    print(hash)

def hash_object(args):
    hash_content(args.content.encode("utf-8"))

def add_file(args):
    with open(args.filename,'rb')as inp:
            content=inp.read()

    hash_content(content)



parser=argparse.ArgumentParser(description='A simple vcs project')
subparsers=parser.add_subparsers(dest="command",help='Available commands')

init_parser=subparsers.add_parser("init",help='Initialize the repo')
init_parser.set_defaults(func=init_repo)

add_parser=subparsers.add_parser("add",help='add a file to objects')
add_parser.add_argument('filename', type=str,help='Name of the file to be added')
add_parser.set_defaults(func=add_file)

hash_object_parser=subparsers.add_parser("hash-object",help='hash content to objects')
hash_object_parser.add_argument('content', type=str,help='content to be added')
hash_object_parser.set_defaults(func=hash_object)

args=parser.parse_args()

if hasattr(args,'func'):
    args.func(args)
