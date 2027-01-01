import argparse
import os

from data import (
    add,
    branch,
    cat_file,
    checkout,
    commit_changes,
    find_repo,
    hash_object,
    init_repo,
    log,
    repo_lock,
    status,
)


def build_parser():
    parser = argparse.ArgumentParser(description="A simple vcs project")
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    init_parser = subparsers.add_parser("init", help="Initialize the repo")
    init_parser.set_defaults(func=init_repo)

    add_parser = subparsers.add_parser("add", help="add a file to objects")
    add_parser.add_argument("filename", type=str, help="Name of the file to be added")
    add_parser.set_defaults(func=add)

    commit_parser = subparsers.add_parser("commit", help="commit changes")
    commit_parser.add_argument("-m", "--message", type=str, required=True, help="message to go with commit")
    commit_parser.set_defaults(func=commit_changes)

    hash_object_parser = subparsers.add_parser("hash-object", help="hash content to objects")
    hash_object_parser.add_argument("content", type=str, help="content to be added")
    hash_object_parser.set_defaults(func=hash_object)

    cat_file_parser = subparsers.add_parser("cat-file", help="print contents from hash")
    cat_file_parser.add_argument("hash", type=str, help="hash for the content to fetch")
    cat_file_parser.set_defaults(func=cat_file)

    branch_parser = subparsers.add_parser("branch", help="create a branch")
    branch_parser.add_argument("branch_name", type=str, help="name of the branch to be created")
    branch_parser.set_defaults(func=branch)

    checkout_parser = subparsers.add_parser("checkout", help="switch to a branch")
    checkout_parser.add_argument("branch_name", type=str, help="branch to be switched to")
    checkout_parser.set_defaults(func=checkout)

    log_parser = subparsers.add_parser("log", help="show commit logs")
    log_parser.set_defaults(func=log)

    status_parser = subparsers.add_parser("status", help="shows working tree status")
    status_parser.set_defaults(func=status)

    return parser


def run_command(args):
    if args.command == "init":
        args.func(args)
        return

    repo_dir = find_repo(os.getcwd())

    if repo_dir is None:
        print("initialize repo first")
        return

    with repo_lock(repo_dir):
        args.func(args)


def main():
    parser = build_parser()
    args = parser.parse_args()
    if hasattr(args, "func"):
        run_command(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
