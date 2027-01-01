# ding

A lightweight, Git-inspired version control system written in Python using SHA-1 content addressing, Zstandard (`compression.zstd`) compression, and JSON-backed trees.

## Requirements

- **Python 3.14+** (uses the standard library `compression.zstd` module)

## Setup

Clone the repository and install `ding` in editable mode:

```bash
pip install -e .
```

This registers the `ding` CLI command via `setup.py`. You can also run it directly without installing:

```bash
python3 ding.py --help
```

## Main Features & Commands

- **Initialize a repository**
  ```bash
  ding init
  ```
  Creates a `.ding` directory with object storage, refs (`main`), and `index.json`.

- **Stage files or directories**
  ```bash
  ding add <file_or_dir>
  ```
  Streams and compresses files into `.ding/objects/`, updates `index.json` with repo-root-relative paths, stages deletions, and respects `.dingignore`.

- **Check working tree status**
  ```bash
  ding status
  ```
  Shows staged changes (`[add]`, `[modified]`, `[remove]`) and untracked/working-tree differences.

- **Commit changes**
  ```bash
  ding commit -m "your message"
  ```
  Hashes the current index as a tree and records a commit on the active branch.

- **View commit history**
  ```bash
  ding log
  ```
  Displays commits reachable from the current `HEAD`.

- **Branch & switch**
  ```bash
  ding branch <branch_name>
  ding checkout <branch_name>
  ```
  Creates branches and switches between them with checks for staged changes, uncommitted edits/deletions, empty directory cleanup, and file/directory collisions.

- **Inspect objects**
  ```bash
  ding hash-object "<content>"
  ding cat-file <hash>
  ```
  Store or print raw compressed objects by SHA-1 hash.
