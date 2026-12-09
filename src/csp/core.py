# csp/core.py  D.S. Leonard 2026
# A little like uv lock --upgrade, but for cmake :P
# Use branch names for tags in package-sources.cmake; package-lock.cmake pins them to SHAs.

#Names available
#from  'csp'.core import *
__all__=[
    'csp',
]
# Set __export__all__ to True to elevate names in __all__ to package level,  ie now
# from 'csp' import *
# For single-class modules, this prevents my_class.MyClass() redundancy or manual __init__.py maintenance.
__export_all__ = True


#Main entry point for project.
#Edit project.scripts in pyproject.toml if you rename it, or to change the cli name


"""Maintain package-sources.cmake (loose refs) and package-lock.cmake (SHAs) for CPM.

  csp sync   [--build BUILD] [--configure [--source DIR]] [--lock FILE] [--sources FILE] [--overrides] [--overrides-file=FILE] [--share] [--prune] [--no-initialize]
  csp update [--build BUILD] (--all | --all-overrides | NAME ...) [same options]
  csp override (--editable | --branches REF | --url NAME URL[#REF] ... | --remove) [targets] [--init-branch BRANCH] [--local] [--sources-root DIR] [--no-initialize] [--no-lock] [--create-branch] [same options]
  csp check  [--lock FILE] [--allow-absolute-shared-paths]

sync:   1. add packages from BUILD/cpm-package-lock.cmake that are missing from package-sources.cmake
        2. lock every package that is _then_ in sources but not in the lock
        Existing sources and lock entries are never touched, with one exception: a "stub"
        sources entry (no GIT_REPOSITORY, e.g. created while a CPM_<NAME>_SOURCE override was
        active) is replaced as soon as a build lock entry with a real repo shows up.
        Stubs are never written to the lock file.

update: First runs sync, then updates locks in specified package (or --all) in package-lock.cmake
        to the latest commit on the tip of the branch specified in package-sources.cmake.
        You run this to move to the latest or can change the branch first and use it to switch to,
        for example, develop branch.

        Lock-only changes are skipped: When the ref is a branch, the old pin is diffed against
        the branch tip, and if nothing outside the lock/sources files differs, (see --ignore-path)
        and the pinned commit is reachable from the tip, the old pin is kept.   A dependency's
        own lock files are never read when it is fetched, so changes that touch
        only them can't change what a consumer builds, and skipping them stops two repos
        that lock each other from chasing each other's bump commits forever.
        Tags and SHAs are always pinned exactly as written.

nolock: append "# nolock" to a package's GIT_TAG line in package-sources.cmake to leave it
        unpinned.  Its lock entry is written as "GIT_TAG <ref>  # nolock" (the same ref, no SHA,
        no network access), so CPM follows that branch at configure time.  Every sync/update
        regenerates it, so the lock never needs hand edits.  Use it for a dependency whose
        commits must never force a commit here (e.g. a demo).  A lock entry with no SHA whose
        sources entry has no "# nolock" is stale (e.g. an old hand edit) and is pinned.
        "# nolock" also works in source-overrides.cmake, separately: there it unpins only the
        local package-lock.local.cmake (following the override's GIT_TAG, else the sources
        ref).  The shared lock is then pinned from the sources repo and ref, as if that
        override didn't exist: the local build doesn't use the pin, so it has no say in it.
        Write a space before the "#": "GIT_TAG master#nolock" is read as one tag.

:EDITABLE: GIT_TAG :EDITABLE with the directory in GIT_REPOSITORY links that directory instead
        of fetching (the wrapper does the linking).  Nothing is resolved or pinned, so a
        "# nolock" on it has no effect (it is warned about).  The directory is a plain path
        (absolute, ~, or relative) or a file:///absolute/path URL.  Other file: forms
        (file:rel, file:/abs) are refused because they are not compatible with altnernative use
        with real branches anyway. Put it in source-overrides.cmake: a relative path is
        resolved against the lock file's
        directory (= CMAKE_SOURCE_DIR).
        The tag may carry parameters: GIT_TAG :EDITABLE:INIT_BRANCH=<branch>.  (':' can't occur
        in a git ref, so the prefix is unambiguous; split on the first '=' only.)  With
        --overrides, if the directory is missing or empty, this script clones the URL from
        package-sources.cmake into it, on INIT_BRANCH if given, else on the sources ref when
        that is a branch, else the remote's default branch.  A directory with anything in it
        is never touched.  The wrapper only needs to know the entry is :EDITABLE.
       `check`  accepts a relative path in the shared lock (noting it if the directory is not
        found here), fails on an absolute or file:/// path unless --allow-absolute-shared-paths
        is given (then it warns loudly, for site installations with a fixed layout), and
        always fails on ~.  ~ works for local sources only because
        this script expands it in the local locks. CPS could handle ~, but for now it doesn't.

override: creates and edits entries in the overrides file (source-overrides.cmake, or
        --overrides-file) so you don't have to hand-write them.  It then re-pins the local lock
        for the packages it touched (the shared lock is left alone unless --share).  It runs the
        same sync step first, so it needs a build dir like sync/update does.  Exactly one mode:

        --branches REF  NAME... | --all | --all-overrides
            Set the GIT_TAG of each target to REF (a branch, a tag, :EDITABLE, or
            :EDITABLE:INIT_BRANCH=x).  A target that already has an override entry has only that
            entry modified in place (comments survive).  One that doesn't gets a new entry
            copied from package-sources.cmake (else the lock).  --all-overrides only modifies;
            --all prints how many entries it creates and how many it modifies.
        --editable  NAME... | --all | --all-overrides
            Link each target to a local clone (GIT_TAG :EDITABLE).  Shorthand for
            --branches :EDITABLE; with --init-branch, for --branches :EDITABLE:INIT_BRANCH=BRANCH.
            The raw --branches forms still work.
        --init-branch BRANCH   (with --editable, --branches or --url)
            Branch to clone on when an empty local directory is initialized and the manifests
            name no branch for it: a SHA or tag ref, or an :EDITABLE entry with no INIT_BRANCH
            (this then takes precedence over the sources branch).  A branch ref always wins.
            With --editable it is stored in the entry as :EDITABLE:INIT_BRANCH=BRANCH.
        --url NAME URL[#REF]   (repeatable, one package each; no --all)
            Point NAME's override at URL, optionally at REF ('#' separates them, as in pip,
            since branches contain '/' and '@' appears in scp-style URLs).
            URL#:EDITABLE is the explicit "clone from here" form: a remote URL is only the
            clone origin, and the entry's GIT_REPOSITORY becomes the location chosen below.
            A URL that is already a filesystem path is the location itself, and is cloned
            from the sources URL if empty.
        --remove  NAME... | --all-overrides
            Delete override entries (their directories are never touched).

        Where a local clone lives (needed for :EDITABLE, --local, or --sources-root):
          1. the filesystem path in the package's override entry, else in its sources entry
             (an existing local path is never silently relocated);
          2. else <--sources-root>/NAME;
          3. else csp_dev/NAME beside the lock file (and /csp_dev/ is added to .gitignore there).
        Paths under the lock's directory are written relative to it.  The clone origin is
        always the package-sources.cmake URL, never an existing override's URL, so the result
        doesn't depend on who ran it before; name a different origin with --url NAME URL#REF.
        --local   keep a branch override in a local clone (with --branches).
        --create-branch   (--branches or --url#REF) where REF is missing from a local clone, create it
            there (from the sources ref when the clone has it, else from HEAD) instead of skipping the
            package.  Never pushes.  A remote-only override has no clone to create it in, so it is
            still skipped (add --local).  Ignored with --no-initialize, which won't clone.
            Example: override --branches my-feature --local --create-branch libA libB libC
        --no-lock   (--branches or --url) write '# nolock' on the entry's GIT_TAG, so the local lock
            follows the ref instead of pinning a SHA.  Not written on :EDITABLE (no effect there).
            An existing marker is never removed by a later run without it.
        --sources-root DIR   parent directory for clones (with --branches or --url).
        Every local-path override touched goes through the initialize step: an empty or
        missing directory is cloned (on REF, INIT_BRANCH, or the sources branch), a populated
        one is never touched.  If REF doesn't exist in the clone or remote, that package is
        skipped with a message and its override is left as it was.
        --no-initialize (also valid on sync/update): never clone; create the directory if
        missing and warn if it is empty, not a valid git repo, or lacks the branch.

--overrides:  --overrides-file default: source-overrides.cmake, (beside the lock; keep it out of git).
        Create it with `override`, or by copying from package-lock.cmake, which uses the same format.
        Packages are matched by NAME only. For a package it names,
        refs are resolved at the override's GIT_REPOSITORY or path (usually local) and at the
        override's GIT_TAG if it has one, so you can lock a local, unpushed branch.
        The shared lock still records the
        real GIT_REPOSITORY populated from package-sources.cmake, so no local path leaks into the
        shared lock.  The pushed state is not checked here; run `check` before pushing.

        With --overrides, each sync/update also writes a local lock, package-lock.local.cmake,
        beside the shared lock (do not commit), containing the overriden
        GIT_REPOSITORY and resolved SHA, branch, etc. The file is stamped so a stale copy can be recognized.
        CSP PointsCPMUsePackageLock at the local lock file.
        An overridden package's local lock is resolved from the local manifest (source-overrides.cmake).
        The shared lock, even if overridden, is always resolved from package-sources.cmake as if
        there were no overrides, so local state never reaches it unless you pass --share (then
        both get the override-resolved pin).
        A pull that changes the shared lock makes the local lock file
        stale (detected by CSP via the stamp) until the next sync/update --override.
        Each override entry must be explicitly named (via --all or otherwise) to be re-locked.
        Where the shared lock has no SHA (#nolock in sources) or the override itself says "# nolock",
        the overlay entry has no SHA either and follows the override's GIT_TAG as written.
        Without --overrides, the local lock is deleted.

[--overrides] || [--overrides-file=FILE]: apply source-overrides.cmake (or FILE;
        either --overrides for default of source-overrides.cmake, or --overrides=<FILENAME> to
        provide a file.  Without it the overrides file is ignored and package-lock.local.cmake
        is deleted first, so a configure after the run (including --configure here) uses the shared lock.
--all-overrides: update every package the overrides file names; implies --overrides.
--share: also write override-resolved pins to the shared lock (default: the shared lock is
        updated from package-sources.cmake only, as if there were no overrides, and the
        override-resolved pins go only into package-lock.local.cmake).

check:  clone each locked repo (blobless, bare, temporary) and verify the pinned SHA exists,
        i.e. what a fresh CPM configure needs. Catches force-pushed or deleted commits.
        Any branch or tag containing it counts; if the pin isn't on the branch named in
        package-sources.cmake (e.g. a develop SHA on a master target), that is noted and is a failure.
        Overrides are ignored: this is the check against the real remotes.  A nolock entry is
        only checked for its branch or tag still existing there.  :EDITABLE entries are checked
        for portability, not against a remote (see :EDITABLE above).
--allow-absolute-shared-paths: check: accept an absolute :EDITABLE path in the shared lock, with
        a loud warning, instead of failing.

--configure runs `cmake BUILD` with  CPM_INCLUDE_ALL_IN_PACKAGE_LOCK=ON first so the build dir's
                  cpm-package-lock.cmake is current.  It's not necessary if you already configured.
                 dsl_get_repo() already forces CPM_INCLUDE_ALL_IN_PACKAGE_LOCK=ON
                 If BUILD has no CMakeCache.txt it is created (`cmake -S SOURCE -B BUILD`, SOURCE
                 defaulting to the lock file's directory; BUILD defaulting to .csp_build when
                 --configure is used without --build) with a warning: that generic build may not
                 see the dependencies your production build does, so pass your own build dir with
                 --build when build options change dependencies, and avoid --prune on a generic build.
                 When --build is omitted, .csp_build is also configured automatically if the
                 directory or its cpm-package-lock.cmake is missing.
"""
import argparse
import fnmatch
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlparse

DEFAULT_BUILD_DIR = ".csp_build"
DEFAULT_DEV_DIR = "csp_dev"

DECLARE_BLOCK_RE = re.compile(r"^CPMDeclarePackage\(\s*([^\s)]+)(.*?)^\)", re.S | re.M)
STRIP_BLOCK_RE = re.compile(r"(?:^#[^\n]*\n)?^CPMDeclarePackage\(\s*([^\s)]+)(.*?)^\)[ \t]*\n?", re.S | re.M)
GIT_TAG_RE = re.compile(r"(\bGIT_TAG\s+)(\S+)([ \t]*#[^\n]*)?")
GIT_REPO_RE = re.compile(r"(\bGIT_REPOSITORY\s+)(\S+)")

LOCK_HEADER = ("# CPM Package Lock\n# Generated by csp from package-sources.cmake. Commit this file.\n"
               "# DO NOT EDIT BY HAND.  Branches, pins and '# nolock' go in package-sources.cmake\n\n")
SOURCES_HEADER = ("# CPM Package Sources: loose refs (branches, tags). Edit here, then run csp.\n"
                  "# Append '# nolock' to a GIT_TAG to leave that package unpinned.\n\n")
OVERRIDES_HEADER = ("# Local source overrides: same format as package-lock.cmake. Do not commit.\n"
                    "# Entries are created and edited by 'csp override'; hand edits are fine.\n\n")

# Files whose changes can't affect a consumer: a fetched dependency's own lock/sources
# files are never read (only the top-level project's CPM_LOCK_FILE is).
DEFAULT_IGNORE_PATHS = ["package-lock.cmake", "package-sources.cmake"]


def read_text(path):
    return open(path, encoding="utf-8").read() if os.path.exists(path) else ""


def write_if_changed(path, content):
    if read_text(path) == content:
        return False
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        handle.write(content)
    os.replace(temp_path, path)
    print(f"wrote {path}")
    return True


def parse_declarations(content):
    """-> ordered {package_name: block_text}. Commented-out entries are ignored."""
    return {match.group(1): match.group(0) for match in DECLARE_BLOCK_RE.finditer(content)}


def extract_field(block, key):
    match = re.search(rf"(?:^|\s){key}\s+(\S+)", block)
    return match.group(1) if match else None


def is_stub(block):
    """A stub has no repo to lock (override or local source). Replaceable in sources, never locked."""
    return not extract_field(block, "GIT_REPOSITORY")


COMMIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)
SHORT_SHA_RE = re.compile(r"^[0-9a-f]{6,39}$", re.IGNORECASE)


NOLOCK_RE = re.compile(r"#[^\n]*\bnolock\b", re.IGNORECASE)


def looks_like_sha(ref):
    return bool(ref) and bool(COMMIT_SHA_RE.match(ref) or SHORT_SHA_RE.match(ref))


def is_nolock(block):
    """The package asked to stay unpinned: '# nolock' in a comment inside its block."""
    return bool(NOLOCK_RE.search(block))


def is_sha_pin(block):
    """A lock entry that pins a full commit SHA (what the script writes for pinned packages)."""
    tag = extract_field(block, "GIT_TAG")
    return bool(tag and COMMIT_SHA_RE.match(tag))


EDITABLE_TAG = ":EDITABLE"


def is_editable_tag(tag):
    """':EDITABLE' or ':EDITABLE:K=V...'.  ':' can't occur in a git ref, so the prefix is unambiguous."""
    return bool(tag) and (tag == EDITABLE_TAG or tag.startswith(EDITABLE_TAG + ":"))


def editable_params(tag):
    """':EDITABLE:K=V:K2=V2' -> {'K': 'V', ...}.  Branches can't contain ':'; split on the first '='."""
    params = {}
    for part in tag.split(":")[2:]:
        key, _, value = part.partition("=")
        params[key] = value
    return params


def is_editable(block):
    """GIT_TAG :EDITABLE[:params]: link to the directory in GIT_REPOSITORY, nothing to resolve or pin."""
    return is_editable_tag(extract_field(block, "GIT_TAG"))


def is_machine_specific_path(path):
    """An :EDITABLE path that only works on a machine with that exact layout."""
    return os.path.isabs(path) or path.startswith("file:")


def local_dir(url):
    """Directory an :EDITABLE GIT_REPOSITORY names, or None if it is a remote URL."""
    if url.startswith("file:///"):
        path = unquote(urlparse(url).path)
        return path[1:] if re.match(r"^/[A-Za-z]:/", path) else path
    if "://" in url or re.match(r"^([^/@:]+@)?[^/@:]{2,}:", url):
        return None
    return url


def expand_short_sha(repo_url, short_sha):
    with tempfile.TemporaryDirectory() as temp_dir:
        clone_result = subprocess.run(
            ["git", "clone", "--bare", "--quiet", "--filter=blob:none", repo_url, temp_dir],
            capture_output=True,
            text=True,
            env=git_env(),
        )
        if clone_result.returncode != 0:
            sys.exit(f"git clone failed while expanding '{short_sha}' in {repo_url}: {clone_result.stderr.strip()}")
        rev_result = subprocess.run(
            ["git", "-C", temp_dir, "rev-parse", "--verify", f"{short_sha}^{{commit}}"],
            capture_output=True,
            text=True,
            env=git_env(),
        )
        if rev_result.returncode != 0:
            sys.exit(f"cannot resolve short SHA '{short_sha}' in {repo_url}")
        return rev_result.stdout.strip().lower()


def git_env():
    return dict(os.environ, GIT_TERMINAL_PROMPT="0")


PROJECT_DIR = os.getcwd()   # reassigned in main(): the lock file's directory (= CMAKE_SOURCE_DIR)


def access_url_for(package_name, url):
    """Normalize an override's repo to what both git and the cmake wrapper can use as is.

    URLs (scheme://, file:///abs, scp-style host:path) pass through.  Anything else is a
    path: ~ is expanded and relative paths are resolved against PROJECT_DIR, the directory
    holding the lock file, which is where the wrapper's CMAKE_SOURCE_DIR must be for the
    lock files to work at all.  The overlay and every git call therefore see one absolute
    path.  file: forms other than file:///abs are refused: git reads them as scp-style ssh.
    """
    url = os.path.expanduser(url)
    if url.startswith("file:///"):
        return url
    if url.startswith("file:"):
        sys.exit(f"override for {package_name}: '{url}' is not a form git accepts as local; "
                 f"use a plain path or file:///abs/path")
    if "://" in url or re.match(r"^([^/@:]+@)?[^/@:]{2,}:", url):
        return url
    return os.path.normpath(os.path.join(PROJECT_DIR, url))


def resolve_ref(repo_url, git_ref):
    """-> (sha, kind) where kind is 'sha', 'branch' or 'tag'."""
    if COMMIT_SHA_RE.match(git_ref):
        return git_ref.lower(), "sha"

    result = subprocess.run(
        [
            "git",
            "ls-remote",
            repo_url,
            f"refs/heads/{git_ref}",
            f"refs/tags/{git_ref}",
            f"refs/tags/{git_ref}^{{}}",
        ],
        capture_output=True,
        text=True,
        env=git_env(),
    )
    if result.returncode != 0:
        sys.exit(f"git ls-remote failed for {repo_url}: {result.stderr.strip()}")

    refs_by_name = {}
    for line in result.stdout.splitlines():
        commit_sha, full_ref_name = line.split("\t")
        refs_by_name[full_ref_name] = commit_sha

    candidates = (  # peeled tag first
        (f"refs/tags/{git_ref}^{{}}", "tag"),
        (f"refs/heads/{git_ref}", "branch"),
        (f"refs/tags/{git_ref}", "tag"),
    )
    for candidate, kind in candidates:
        if candidate in refs_by_name:
            return refs_by_name[candidate], kind

    if SHORT_SHA_RE.match(git_ref):
        return expand_short_sha(repo_url, git_ref.lower()), "sha"

    sys.exit(f"cannot resolve '{git_ref}' in {repo_url}")


# ---------------------------------------------------------------------------------------
# Local-clone helpers shared by `override` and the initialize step
# ---------------------------------------------------------------------------------------

def is_git_toplevel(path):
    """True if `path` is itself a git working tree (not merely a folder inside someone else's)."""
    result = subprocess.run(["git", "-C", path, "rev-parse", "--show-toplevel"],
                            capture_output=True, text=True, env=git_env())
    return result.returncode == 0 and os.path.realpath(result.stdout.strip()) == os.path.realpath(path)


def ref_in_clone(path, ref):
    """True if branch or tag `ref` exists in the clone (local branch, origin's branch, or tag)."""
    for full in (f"refs/heads/{ref}", f"refs/remotes/origin/{ref}", f"refs/tags/{ref}"):
        found = subprocess.run(["git", "-C", path, "rev-parse", "--verify", "--quiet", f"{full}^{{commit}}"],
                               capture_output=True, env=git_env())
        if found.returncode == 0:
            return True
    return False


def remote_has_ref(package_name, url, ref):
    """True/False if branch or tag `ref` is on `url`; None if that can't be determined."""
    result = subprocess.run(["git", "ls-remote", url, f"refs/heads/{ref}", f"refs/tags/{ref}"],
                            capture_output=True, text=True, env=git_env())
    if result.returncode != 0:
        print(f"  {package_name}: can't reach {url} to check '{ref}': {result.stderr.strip()}")
        return None
    return bool(result.stdout.strip())


def is_populated_dir(path):
    return bool(path) and os.path.isdir(path) and bool(os.listdir(path))


def create_branch_in(package_name, target, ref, source_ref):
    """Create branch `ref` in the clone at `target`, starting from the sources ref when the clone has it
    (origin's branch, else a tag/SHA), else from HEAD.  Never pushes."""
    if ref_in_clone(target, ref):
        return
    start = None
    for candidate in ((f"origin/{source_ref}", source_ref) if source_ref else ()):
        found = subprocess.run(["git", "-C", target, "rev-parse", "--verify", "--quiet", f"{candidate}^{{commit}}"],
                               capture_output=True, env=git_env())
        if found.returncode == 0:
            start = candidate
            break
    cmd = ["git", "-C", target, "checkout", "--quiet", "-b", ref, *([start] if start else [])]
    if subprocess.run(cmd, env=git_env()).returncode != 0:
        print(f"  {package_name}: WARNING could not create branch {ref} in {target}")
        return
    print(f"  {package_name}: created branch {ref} in {target} from {start or 'HEAD'}")


def init_local_override(package_name, override_block, source_block, clone_url=None,
                        initialize=True, check_branch=False, create_ref=None):
    """The initialize step for an override whose GIT_REPOSITORY is a local directory.

    Missing or empty directory: clone `clone_url` (default: the sources URL) into it, on the
    :EDITABLE INIT_BRANCH, else the override's own GIT_TAG, else (for :EDITABLE) the sources
    ref when that is a branch, else the remote's default branch.  A directory with anything in
    it is never touched, only checked (valid git repo; the branch, when check_branch).
    initialize=False (--no-initialize): never clone; create the directory and warn.
    create_ref (--create-branch): a branch the clone is missing; create it (after cloning if need be).
    """
    repo = extract_field(override_block, "GIT_REPOSITORY")
    target = local_dir(access_url_for(package_name, repo)) if repo else None
    if not target:
        print(f"  {package_name}: :EDITABLE override is not a local directory, not initializing")
        return
    if os.path.exists(target) and not os.path.isdir(target):
        sys.exit(f"{package_name}: override target {target} exists and is not a directory")

    tag = extract_field(override_block, "GIT_TAG")
    editable = is_editable_tag(tag)
    wanted = None  # the ref the user asked this directory to be on, if any
    if editable:
        params = editable_params(tag)
        for key in params:
            if key != "INIT_BRANCH":
                print(f"  {package_name}: unknown :EDITABLE parameter '{key}' ignored")
        wanted = params.get("INIT_BRANCH")
    else:
        wanted = tag

    source_ref = None
    if source_block and not is_editable(source_block):
        source_ref = extract_field(source_block, "GIT_TAG")
    existed = os.path.isdir(target)
    if is_populated_dir(target):  # the user's tree: never touched, only checked
        if not is_git_toplevel(target):
            print(f"  {package_name}: WARNING override path {target} is not a valid git repo")
        elif create_ref:
            create_branch_in(package_name, target, create_ref, source_ref)
        elif check_branch and wanted and not looks_like_sha(wanted) and not ref_in_clone(target, wanted):
            print(f"  {package_name}: WARNING override path {target} does not contain branch {wanted}")
        return

    if not initialize:
        os.makedirs(target, exist_ok=True)
        print(f"  {package_name}: WARNING override path {target} {'exists' if existed else 'was created'} "
              f"but is empty and --no-initialize was passed")
        return

    if clone_url:
        url = clone_url
    elif source_block and not is_editable(source_block):
        url = extract_field(source_block, "GIT_REPOSITORY")
    else:
        url = None
    if not url:
        print(f"  {package_name}: {target} is empty but package-sources.cmake has no URL to clone from")
        return

    branch, detach = (None if create_ref else wanted), None
    if branch and looks_like_sha(branch):
        branch, detach = None, branch
    elif not branch and (editable or create_ref):
        # seed from the sources ref, only if it is a branch (tags/SHAs would detach HEAD)
        ref = extract_field(source_block, "GIT_TAG") if source_block else None
        if ref and resolve_ref(url, ref)[1] == "branch":
            branch = ref
        else:
            print(f"  {package_name}: sources ref {ref} is not a branch; cloning the remote's default branch")

    os.makedirs(os.path.dirname(target), exist_ok=True)
    cmd = ["git", "clone", *(["-b", branch] if branch else []), url, target]
    print(f"  {package_name}: initializing {target} ({branch or detach or 'default branch'}) from {url}")
    if subprocess.run(cmd, env=git_env()).returncode != 0:
        sys.exit(f"{package_name}: git clone failed")
    if detach and subprocess.run(["git", "-C", target, "checkout", "--quiet", "--detach", detach],
                                 env=git_env()).returncode != 0:
        sys.exit(f"{package_name}: could not check out {detach} in {target}")
    if create_ref:
        create_branch_in(package_name, target, create_ref, source_ref)


def pin_is_reachable(package_name, repo_url, sha):
    """True if some branch or tag of the remote contains sha (what a CPM fetch needs),
    False if not, None if that can't be determined (e.g. clone failed: offline)."""
    with tempfile.TemporaryDirectory() as temp_dir:
        clone_result = subprocess.run(
            ["git", "clone", "--bare", "--quiet", "--filter=blob:none", repo_url, temp_dir],
            capture_output=True, text=True, env=git_env(),
        )
        if clone_result.returncode != 0:
            print(f"  {package_name}: clone failed, can't check pin: {clone_result.stderr.strip()}")
            return None
        exists = subprocess.run(
            ["git", "-C", temp_dir, "cat-file", "-e", f"{sha}^{{commit}}"],
            env=git_env(), stderr=subprocess.DEVNULL,
        ).returncode == 0
        if not exists:
            return False
        containing = subprocess.run(
            ["git", "-C", temp_dir, "for-each-ref", "--contains", sha,
             "--format=%(refname:short)", "refs/heads", "refs/tags"],
            capture_output=True, text=True, env=git_env(),
        ).stdout.split()
        return bool(containing)


def clear_unreachable_pins(lock_path):
    """Remove SHA-pinned lock entries that the remote can no longer serve, so a configure
    doesn't fail on them and the following sync re-pins them from package-sources.cmake.
    Entries that can't be checked (clone failed) and nolock entries are left alone."""
    lock_text = read_text(lock_path)
    unreachable = []
    for package_name, block in parse_declarations(lock_text).items():
        repo_url = extract_field(block, "GIT_REPOSITORY")
        pinned_sha = extract_field(block, "GIT_TAG")
        if not repo_url or not pinned_sha or is_nolock(block) or not COMMIT_SHA_RE.match(pinned_sha):
            continue
        if pin_is_reachable(package_name, repo_url, pinned_sha) is False:
            print(f"  {package_name}: pin {pinned_sha[:12]} is not reachable from any branch or tag "
                  f"of {repo_url}; clearing it so it gets re-pinned")
            unreachable.append(package_name)
    if unreachable:
        lock_text = STRIP_BLOCK_RE.sub(
            lambda match: "" if match.group(1) in unreachable else match.group(0), lock_text)
        write_if_changed(lock_path, re.sub(r"\n{3,}", "\n\n", lock_text))
    return unreachable

def is_ignored_path(path, ignore_patterns):
    return any(path == pattern or fnmatch.fnmatch(path, pattern) for pattern in ignore_patterns)


def only_ignored_changes(package_name, repo_url, previous_sha, tip_sha, ignore_patterns, ref_name="the branch tip"):
    """True if the old pin is still fetchable and nothing outside ignore_patterns differs
    between it and the tip.

    Fetchable means some branch or tag of the repo being resolved (the override clone when
    there is an override, else the remote) contains it, since a CPM clone gets every branch.
    A pin left behind by an amend/rebase has the same tree as its replacement but no ref
    reaches it.  The trees are compared directly, so how history got there doesn't matter.
    Any git failure (clone failed, old pin gone after a force-push) returns False, i.e. the
    caller takes the tip, which is the behavior without this feature.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        clone_result = subprocess.run(
            ["git", "clone", "--bare", "--quiet", "--filter=blob:none", repo_url, temp_dir],
            capture_output=True,
            text=True,
            env=git_env(),
        )
        if clone_result.returncode != 0:
            print(f"  {package_name}: clone failed, using branch tip: {clone_result.stderr.strip()}")
            return False

        def git(*args):
            return subprocess.run(["git", "-C", temp_dir, *args], capture_output=True, text=True, env=git_env())

        subject = git("log", "-1", "--format=%s", previous_sha).stdout.strip()
        old_pin = f'old pin {previous_sha[:12]}' + (f' "{subject}"' if subject else "")
        moving = f"re-pinning to {ref_name} {tip_sha[:12]}"

        contains_result = git("for-each-ref", "--contains", previous_sha,
                              "--format=%(refname:short)", "refs/heads", "refs/tags")
        containing = contains_result.stdout.split() if contains_result.returncode == 0 else []
        if not containing:
            print(f"  {package_name}: {old_pin} is on no branch or tag of {repo_url} "
                  f"so it can't be fetched; {moving}")
            return False

        if git("merge-base", "--is-ancestor", previous_sha, tip_sha).returncode != 0:
            print(f"  {package_name}: {old_pin} is on {', '.join(containing[:3])} but not on {ref_name}; {moving}")
            return False

        diff_result = subprocess.run(
            ["git", "-C", temp_dir, "diff", "--name-only", "--no-renames", "-z", previous_sha, tip_sha],
            capture_output=True,
            text=True,
            env=git_env(),
        )
        if diff_result.returncode != 0:
            return False
        changed_paths = [path for path in diff_result.stdout.split("\0") if path]
        return all(is_ignored_path(path, ignore_patterns) for path in changed_paths)


def lock_block(package_name, source_block, previous_lock_block, ignore_patterns, override_block=None,
               scope="shared"):
    """Sources block -> lock block with GIT_TAG '<sha> # <ref>'.

    Returns previous_lock_block (possibly None) when the sources entry is a stub, so an
    existing good pin is never lost and a stub is never written to the lock.
    ignore_patterns: paths whose changes are skipped for branch refs; None disables skipping.
    override_block: this package's entry in source-overrides.cmake, if any.  It changes where
    (and, if it has a GIT_TAG, at which ref) the SHA is resolved; the block written is still
    built from the sources entry, so the real GIT_REPOSITORY is what gets recorded.
    scope: "shared" for the committed lock, "local" when the result is a pin for the local lock only
    (only the wording of the status line differs).
    """
    repo_url = extract_field(source_block, "GIT_REPOSITORY")
    git_ref = extract_field(source_block, "GIT_TAG")
    if not repo_url or not git_ref:
        print(
            f"  {package_name}: no GIT_REPOSITORY/GIT_TAG in sources, not locked "
            f"(filled in automatically when a configure without the override runs, "
            f"or edit package-sources.cmake)"
        )
        return previous_lock_block

    if is_editable_tag(git_ref):  # no SHA to resolve; the wrapper links the path
        notes = ""
        if is_nolock(source_block):
            notes += "; '# nolock' has no effect here"
        if repo_url.startswith("~"):
            notes += "; WARNING: the wrapper does not expand ~, use an absolute or relative path"
        elif is_machine_specific_path(repo_url):
            notes += ("; WARNING: absolute path in the shared lock, only valid on machines "
                      "with this layout")
        print(f"  {package_name}: :EDITABLE in sources, passed through to the lock{notes}")
        return source_block

    access_url, access_ref = repo_url, git_ref  # where the shared pin is resolved
    local_url, local_ref = repo_url, git_ref    # where the local lock fetches from / what it follows
    if override_block:
        local_url = access_url_for(package_name, extract_field(override_block, "GIT_REPOSITORY") or repo_url)
        local_ref = extract_field(override_block, "GIT_TAG") or git_ref
        if not is_nolock(override_block):
            # the local lock uses the shared pin, so it is resolved from the override too.  An
            # unpinned (nolock) override doesn't use it, so it has no say in the shared pin.
            access_url, access_ref = local_url, local_ref
    # one line per package: name the override only when it really changes where/what is resolved
    differs = (access_url, access_ref) != (repo_url, git_ref)
    where = f" @ {access_url} (override)" if differs else ""
    # what the local lock (overlay) does for this package when it is unpinned there
    local_differs = (local_url, local_ref) != (repo_url, git_ref)
    local_unpinned = bool(override_block) and (is_nolock(override_block) or (is_nolock(source_block) and local_differs))
    local_note = (f"; local lock: unpinned, follows {local_ref}" + (f" @ {local_url}" if local_url != repo_url else "")
                  if local_unpinned else "")
    if not local_unpinned and differs and local_url != repo_url:
        local_note = f"; local lock: same pin, fetched from {local_url}"
    # the shared pin is resolved from the override's ref/repo when there is one: say so
    head = f"shared lock pinned from {access_ref}{where}" if differs else access_ref
    if scope == "local":
        head, local_note = f"local lock pinned from {access_ref}{where}", ""

    if is_nolock(source_block):  # unpinned by request: same ref, no resolving, no network
        old_tag = extract_field(previous_lock_block, "GIT_TAG") if previous_lock_block else None
        if previous_lock_block is None:
            was = ""
        elif is_sha_pin(previous_lock_block):
            was = f" (was pinned at {old_tag[:12]})"
        elif is_nolock(previous_lock_block) and old_tag == git_ref:
            was = " (unchanged)"
        else:
            was = f" (was following {old_tag})"
        print(f"  {package_name}: shared lock unpinned, follows {git_ref}{was}{local_note}")
        return GIT_TAG_RE.sub(lambda match: f"{match.group(1)}{git_ref}  # nolock", source_block, count=1)

    resolved_sha, ref_kind = resolve_ref(access_url, access_ref)
    kept_pin = False
    previous_tag = extract_field(previous_lock_block, "GIT_TAG") if previous_lock_block else None
    previous_sha = previous_tag.lower() if previous_tag and COMMIT_SHA_RE.match(previous_tag) else None

    if (
            ignore_patterns is not None
            and ref_kind == "branch"
            and previous_sha
            and resolved_sha != previous_sha
            and only_ignored_changes(package_name, access_url, previous_sha, resolved_sha, ignore_patterns, access_ref)
    ):
        print(f"  {package_name}: only lock files changed since {previous_sha[:12]}, keeping pin{where}{local_note}")
        resolved_sha = previous_sha
        kept_pin = True

    if resolved_sha != previous_sha:
        print(
            f"  {package_name}: {head} -> {resolved_sha[:12]}"
            + (f" (was {previous_sha[:12]})" if previous_sha
               else " (was unpinned)" if previous_lock_block is not None else "")
            + local_note
        )
    elif not kept_pin:
        print(f"  {package_name}: {head} unchanged at {resolved_sha[:12]}{local_note}")
    tag_value = resolved_sha if resolved_sha == access_ref else f"{resolved_sha} # {access_ref}"
    return GIT_TAG_RE.sub(lambda match: match.group(1) + tag_value, source_block, count=1)


def override_differs(package_name, source_block, override_block):
    """True if the override changes where, or at which ref, the package is resolved."""
    repo_url = extract_field(source_block, "GIT_REPOSITORY")
    git_ref = extract_field(source_block, "GIT_TAG")
    if not repo_url or not git_ref:
        return False
    override_repo = extract_field(override_block, "GIT_REPOSITORY")
    url = access_url_for(package_name, override_repo) if override_repo else repo_url
    ref = extract_field(override_block, "GIT_TAG") or git_ref
    return (url, ref) != (repo_url, git_ref)


def read_previous_local_entries(overlay_path):
    """The previous overlay's entries, which hold the local pins kept between runs.
    They are kept whatever the overrides file says now; only naming the package re-resolves."""
    return parse_declarations(read_text(overlay_path))

def write_overlay(overlay_path, lock_path, override_entries, source_entries, local_pins=None):
    """Derived, uncommitted copy of the lock: same pins, but each overridden package's
    GIT_REPOSITORY is the override's.  Stamped with the lock's sha256 so the consumer can
    refuse a stale copy.  Removed when nothing applies.  -> True if the file changed.
    local_pins: {name: sha} for overridden packages whose pin was resolved from the override
    (without --share the shared lock holds the shared pin instead)."""
    local_pins = local_pins or {}
    lock_entries = parse_declarations(read_text(lock_path))
    overridden = {
        name for name in lock_entries
        if name in override_entries
           and (name in local_pins or extract_field(override_entries[name], "GIT_REPOSITORY")
                or is_nolock(override_entries[name]))
    }
    if not overridden:
        if os.path.exists(overlay_path):
            os.remove(overlay_path)
            print(f"removed {overlay_path}")
            return True
        return False
    with open(lock_path, "rb") as handle:
        stamp = hashlib.sha256(handle.read()).hexdigest()
    output_lines = [
        "# CPM Package Lock with local overrides. Generated by csp, do not commit.\n"
        "# DO NOT EDIT BY HAND.  Place branches OR pins in source-overrides.cmake\n\n"
        f"# lock-sha256: {stamp}\n\n"
    ]
    for name, block in lock_entries.items():
        if name in overridden:
            override_repo = extract_field(override_entries[name], "GIT_REPOSITORY")
            if override_repo:
                url = access_url_for(name, override_repo)
                block = GIT_REPO_RE.sub(lambda match: match.group(1) + url, block, count=1)
            ref = extract_field(override_entries[name], "GIT_TAG")
            source_block = source_entries.get(name)
            local_ref = ref or (extract_field(source_block, "GIT_TAG") if source_block else None)
            if is_editable_tag(ref):  # link to the override's directory: nothing to pin; full tag passes through
                block = GIT_TAG_RE.sub(lambda match: f"{match.group(1)}{ref}", block, count=1)
            elif name in local_pins:  # pinned locally from the override: the shared lock has its own pin
                block = GIT_TAG_RE.sub(
                    lambda match: f"{match.group(1)}{local_pins[name]} # {local_ref or 'override'} (override)",
                    block, count=1)
            elif is_nolock(override_entries[name]) and is_sha_pin(block) and local_ref:
                # unpinned locally only: the shared lock keeps its SHA, the overlay follows the ref
                block = GIT_TAG_RE.sub(lambda match: f"{match.group(1)}{local_ref}  # nolock (override)", block, count=1)
            elif ref and not is_sha_pin(block):  # nolock entry: no SHA to protect, so the override's ref applies
                block = GIT_TAG_RE.sub(lambda match: f"{match.group(1)}{ref}  # nolock (override)", block, count=1)
            elif ref and not COMMIT_SHA_RE.match(ref):  # comment only: the pin is still the lock's SHA
                block = GIT_TAG_RE.sub(
                    lambda match: f"{match.group(1)}{match.group(2)} # {ref} (override)"
                    if COMMIT_SHA_RE.match(match.group(2)) else match.group(0),
                    block,
                    count=1,
                )
        output_lines.append(f"# {name}\n{block}\n\n")
    return write_if_changed(overlay_path, "".join(output_lines))


# ---------------------------------------------------------------------------------------
# `override`: create / edit / remove entries in the overrides file
# ---------------------------------------------------------------------------------------

def set_field(block, key, value, keep_comment=True):
    """Set GIT_REPOSITORY or GIT_TAG in a declaration block, in place (adding the line if absent).
    keep_comment: keep a trailing '# ...' on the GIT_TAG line (a copy of a sources entry drops it,
    so a sources '# nolock' doesn't silently become an override '# nolock')."""
    pattern = GIT_TAG_RE if key == "GIT_TAG" else GIT_REPO_RE
    if pattern.search(block):
        if key == "GIT_TAG":
            return pattern.sub(
                lambda m: m.group(1) + value + ((m.group(3) or "") if keep_comment else ""), block, count=1)
        return pattern.sub(lambda m: m.group(1) + value, block, count=1)
    index = block.rfind("\n)")
    return block[:index + 1] + f"    {key} {value}\n" + block[index + 1:]


def add_nolock(block):
    """Mark the GIT_TAG line '# nolock' (appending to an existing comment); no-op if already marked."""
    if is_nolock(block):
        return block
    return GIT_TAG_RE.sub(
        lambda m: m.group(1) + m.group(2) + (m.group(3) + " nolock" if m.group(3) else "  # nolock"),
        block, count=1)


def path_for_entry(path):
    """Written relative to the lock's directory when under it (that is what the wrapper resolves
    against); otherwise absolute."""
    relative = os.path.relpath(path, PROJECT_DIR)
    if relative == "." or relative.startswith(".."):
        return path
    return relative.replace(os.sep, "/")


def ensure_gitignore(directory, entry):
    path = os.path.join(directory, ".gitignore")
    text = read_text(path)
    if entry in text.splitlines():
        return
    if text and not text.endswith("\n"):
        text += "\n"
    write_if_changed(path, text + entry + "\n")


def ref_check(package_name, ref, target, clone_url, remote_url, initialize, create=False):
    """Is `ref` obtainable where the override will get it?  True = go ahead, False = skip the
    package (message printed).  A populated clone is asked directly; an empty/missing target is
    checked on the URL it will be cloned from (not at all with --no-initialize, which warns later);
    a remote override is checked on its URL.  Returns "create" instead of False when the ref is
    missing from a clone and create (--create-branch) allows making it there."""
    if not ref or looks_like_sha(ref):
        return True
    if is_populated_dir(target):
        if is_git_toplevel(target) and not ref_in_clone(target, ref):
            if create:
                return "create"
            print(f"  {package_name}: {target} does not contain branch {ref}; override left unchanged")
            return False
        return True
    if target:
        if not initialize:
            if create:
                print(f"  {package_name}: --create-branch ignored: --no-initialize won't clone")
            return True
        url = clone_url
    else:
        url = remote_url
    if not url:
        return True
    found = remote_has_ref(package_name, url, ref)
    if found is None:
        print(f"  {package_name}: skipped, override left unchanged")
        return False
    if not found:
        if create and target:
            return "create"
        print(f"  {package_name}: branch '{ref}' not found at {url}; override left unchanged"
              + (" (a remote override has no clone to create it in; add --local)" if create else ""))
        return False
    return True


def apply_override_edits(args, overrides_path, source_entries, lock_entries, initialize):
    """Run the `override` command's edit on the overrides file.
    -> ({name: clone_url or None} for the packages whose entry was written (they get initialized
    and re-locked locally), {name: branch to create} for --create-branch)."""
    text = read_text(overrides_path)
    entries = parse_declarations(text)
    edited = {}
    creates = {}
    counts = {"created": 0, "modified": 0, "unchanged": 0, "skipped": 0, "removed": 0}
    state = {"text": text, "default_dir": False}

    def source_for(name):
        block = source_entries.get(name) or lock_entries.get(name)
        if block is None:
            print(f"  {name}: not in package-sources.cmake or the lock, skipped")
        elif is_stub(block):
            print(f"  {name}: its sources entry has no GIT_REPOSITORY (a stub), skipped")
            block = None
        if block is None:
            counts["skipped"] += 1
        return block

    def locate(name, source):
        """-> directory for a local clone: an existing local path, else --sources-root/NAME, else csp_dev/NAME."""
        base_repo = extract_field(entries.get(name) or source, "GIT_REPOSITORY")
        path = local_dir(access_url_for(name, base_repo)) if base_repo else None
        if path:
            return path
        if args.sources_root:
            return os.path.join(os.path.abspath(os.path.expanduser(args.sources_root)), name)
        state["default_dir"] = True
        return os.path.join(PROJECT_DIR, DEFAULT_DEV_DIR, name)

    def commit(name, block, clone_url):
        old = entries.get(name)
        if old is None:
            state["text"] = (state["text"] or OVERRIDES_HEADER).rstrip("\n") + f"\n\n# {name}\n{block}\n"
            counts["created"] += 1
        elif old == block:
            counts["unchanged"] += 1
        else:
            state["text"] = state["text"].replace(old, block, 1)
            counts["modified"] += 1
        entries[name] = block
        edited[name] = clone_url

    def mark_nolock(name, block):
        if not args.no_lock:
            return block
        if is_editable(block):
            print(f"  {name}: --no-lock has no effect on :EDITABLE, not written")
            return block
        return add_nolock(block)

    def note_dropped_url(name, new_repo):
        old_repo = extract_field(entries.get(name, ""), "GIT_REPOSITORY") if name in entries else None
        if old_repo and old_repo != new_repo and local_dir(access_url_for(name, old_repo)) is None:
            print(f"  {name}: replacing override URL {old_repo}; clones come from the sources URL "
                  f"(use --url {name} URL#:EDITABLE to clone from elsewhere)")

    if args.remove:
        names = list(entries) if args.all_overrides else args.names
        for name in names:
            if name not in entries:
                print(f"  {name}: no override entry, nothing to remove")
                counts["skipped"] += 1
                continue
            state["text"] = STRIP_BLOCK_RE.sub(
                lambda match, wanted=name: "" if match.group(1) == wanted else match.group(0), state["text"])
            del entries[name]
            counts["removed"] += 1
            print(f"  {name}: override removed (any local directory is left alone)")
        state["text"] = re.sub(r"\n{3,}", "\n\n", state["text"])

    elif args.branches:
        branch = args.branches
        if args.all:
            names = list(source_entries)
        elif args.all_overrides:
            names = list(entries)
        else:
            names = args.names
        if args.all:
            creating = sum(1 for name in names if name not in entries)
            print(f"  --all: creating {creating} override entr{'y' if creating == 1 else 'ies'}, "
                  f"modifying {len(names) - creating}")
        editable = is_editable_tag(branch)
        for name in names:
            source = source_for(name)
            if source is None:
                continue
            existing = entries.get(name)
            needs_location = editable or args.local or bool(args.sources_root)
            clone_url = None
            if needs_location:
                target = locate(name, source)
                new_repo = path_for_entry(target)
                note_dropped_url(name, new_repo)
                remote_url = None
            else:
                base_repo = extract_field(existing or source, "GIT_REPOSITORY")
                target = local_dir(access_url_for(name, base_repo)) if base_repo else None
                new_repo = None
                remote_url = access_url_for(name, base_repo) if base_repo and not target else None
            check = editable_params(branch).get("INIT_BRANCH") if editable else branch
            verdict = ref_check(name, check, target, extract_field(source, "GIT_REPOSITORY"), remote_url,
                                initialize, args.create_branch)
            if verdict is False:
                counts["skipped"] += 1
                continue
            if verdict == "create":
                creates[name] = check
            block = existing or source
            if new_repo:
                block = set_field(block, "GIT_REPOSITORY", new_repo)
            block = mark_nolock(name, set_field(block, "GIT_TAG", branch, keep_comment=existing is not None))
            print(f"  {name}: override {'created' if existing is None else 'updated'}: "
                  f"{new_repo or extract_field(block, 'GIT_REPOSITORY')} @ {branch}")
            commit(name, block, clone_url)

    elif args.url:
        for name, spec in args.url:
            source = source_for(name)
            if source is None:
                continue
            existing = entries.get(name)
            url, _, tag = spec.partition("#")
            tag = tag or None
            url_dir = local_dir(access_url_for(name, url))
            clone_url = None
            remote_url = None
            if tag and is_editable_tag(tag):
                if url_dir:       # a path: it is the location, cloned from the sources URL if empty
                    target, new_repo = url_dir, url
                else:             # a remote URL: it is only the clone origin
                    clone_url = url
                    target = locate(name, source)
                    new_repo = path_for_entry(target)
                    note_dropped_url(name, new_repo)
                check = editable_params(tag).get("INIT_BRANCH")
            else:
                target, new_repo, check = url_dir, url, tag
                if not url_dir:
                    remote_url = url
            origin = clone_url or extract_field(source, "GIT_REPOSITORY")
            verdict = ref_check(name, check, target, origin, remote_url, initialize, args.create_branch)
            if verdict is False:
                counts["skipped"] += 1
                continue
            if verdict == "create":
                creates[name] = check
            block = set_field(existing or source, "GIT_REPOSITORY", new_repo)
            if tag or existing is None:
                block = set_field(block, "GIT_TAG", tag or extract_field(block, "GIT_TAG"),
                                  keep_comment=existing is not None)
            block = mark_nolock(name, block)
            print(f"  {name}: override {'created' if existing is None else 'updated'}: "
                  f"{new_repo} @ {extract_field(block, 'GIT_TAG')}")
            commit(name, block, clone_url)

    if state["text"] != text:
        os.makedirs(os.path.dirname(overrides_path) or ".", exist_ok=True)
        write_if_changed(overrides_path, state["text"])
    if state["default_dir"] and edited:
        ensure_gitignore(PROJECT_DIR, f"/{DEFAULT_DEV_DIR}/")
    print("  override: " + ", ".join(f"{count} {word}" for word, count in counts.items() if count))
    return edited, creates


def check_lockfile(lock_path, sources_path, allow_absolute=False):
    lock_entries = parse_declarations(read_text(lock_path))
    source_entries = parse_declarations(read_text(sources_path))
    if not lock_entries:
        sys.exit(f"no entries in {lock_path}")
    failures = 0
    for package_name, block in lock_entries.items():
        repo_url = extract_field(block, "GIT_REPOSITORY")
        pinned_sha = extract_field(block, "GIT_TAG")

        # :EDITABLE first: it has no remote to check, only portability.  (Must precede the
        # nolock branch, which would send the path to git ls-remote.)
        if repo_url and is_editable_tag(pinned_sha):
            if is_nolock(block):
                print(f"  {package_name}: WARNING '# nolock' has no effect on :EDITABLE (nothing is pinned)")
            if repo_url.startswith("~"):
                print(f"  {package_name}: :EDITABLE path {repo_url} uses ~, which the wrapper does not "
                      f"expand; use an absolute or relative path")
                failures += 1
            elif is_machine_specific_path(repo_url):
                if allow_absolute:
                    print(f"  {package_name}: WARNING :EDITABLE with absolute path {repo_url} in the shared "
                          f"lock.  It only works on machines with that exact layout (allowed by "
                          f"--allow-absolute-shared-paths)")
                else:
                    print(f"  {package_name}: :EDITABLE with absolute path {repo_url} in the shared lock; "
                          f"use a path relative to the lock's directory, or pass "
                          f"--allow-absolute-shared-paths if this is a deliberate site installation")
                    failures += 1
            else:
                target = os.path.normpath(os.path.join(os.path.dirname(lock_path), repo_url))
                missing = "" if os.path.isdir(target) else " (directory not found here)"
                print(f"  {package_name}: :EDITABLE, relative path {repo_url} ok{missing}")
            continue

        if repo_url and pinned_sha and is_nolock(block) and not COMMIT_SHA_RE.match(pinned_sha):
            found = subprocess.run(
                ["git", "ls-remote", repo_url, f"refs/heads/{pinned_sha}", f"refs/tags/{pinned_sha}"],
                capture_output=True, text=True, env=git_env(),
            )
            if found.returncode == 0 and found.stdout.strip():
                print(f"  {package_name}: nolock, follows {pinned_sha} (exists)")
            else:
                print(f"  {package_name}: nolock, but {pinned_sha} was not found in {repo_url}")
                failures += 1
            continue
        if not repo_url or not pinned_sha or not COMMIT_SHA_RE.match(pinned_sha):
            print(f"  {package_name}: not a SHA pin and not nolock, skipped")
            continue
        with tempfile.TemporaryDirectory() as temp_dir:
            clone_result = subprocess.run(
                ["git", "clone", "--bare", "--quiet", "--filter=blob:none", repo_url, temp_dir],
                capture_output=True,
                text=True,
                env=git_env(),
            )
            if clone_result.returncode != 0:
                print(f"  {package_name}: clone failed: {clone_result.stderr.strip()}")
                failures += 1
                continue
            commit_exists = (
                    subprocess.run(
                        ["git", "-C", temp_dir, "cat-file", "-e", f"{pinned_sha}^{{commit}}"],
                        env=git_env(),
                        stderr=subprocess.DEVNULL,
                    ).returncode
                    == 0
            )
            containing = []
            if commit_exists:
                containing = subprocess.run(
                    ["git", "-C", temp_dir, "for-each-ref", "--contains", pinned_sha,
                     "--format=%(refname:short)", "refs/heads", "refs/tags"],
                    capture_output=True,
                    text=True,
                    env=git_env(),
                ).stdout.split()
        # fetchable is what a fresh configure needs; the sources ref is only a note
        source_block = source_entries.get(package_name)
        source_ref = extract_field(source_block, "GIT_TAG") if source_block else None
        on_target = (
                not source_ref or not containing
                or COMMIT_SHA_RE.match(source_ref) or SHORT_SHA_RE.match(source_ref)  # pinned in sources: nothing to compare
                or source_ref in containing
        )
        if not commit_exists:
            print(f"  {package_name}: {pinned_sha[:12]} MISSING from remote "
                  f"(not pushed, or history rewritten: update {package_name})")
            failures += 1
        elif not on_target:
            print(f"  {package_name}: {pinned_sha[:12]} is not on {source_ref} "
                  f"(on: {', '.join(containing[:3])}); merge or push it, or update {package_name}")
            failures += 1
        else:
            print(f"  {package_name}: {pinned_sha[:12]} ok")
    sys.exit(1 if failures else 0)

class CspHelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Keep the docstring's layout, and give the option column room so help text lines up."""
    def __init__(self, prog):
        super().__init__(prog, max_help_position=34, width=110)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="csp",
        description=__doc__,
        formatter_class=CspHelpFormatter,
        add_help=False,   # re-added below so -h/--help sits in its own group
    )

    cmds = parser.add_argument_group("command")
    cmds.add_argument("cmd", choices=["sync", "update", "override", "develop", "check"], metavar="COMMAND",
                      help="sync | update | override | develop | check")
    cmds.add_argument("names", nargs="*", metavar="NAME",
                      help="update/override: packages to act on")

    files = parser.add_argument_group("files")
    files.add_argument("--lock", default="package-lock.cmake", metavar="FILE",
                       help="shared lock file; may include a path (default: %(default)s)")
    files.add_argument("--sources-file", metavar="FILE",
                       help="default: package-sources.cmake beside the lock")
    files.add_argument("--overrides-file", default=None, metavar="FILE",
                       help="apply local overrides from FILE, beside the lock "
                            "(default: source-overrides.cmake); implies --overrides")

    build = parser.add_argument_group("build directory")
    build.add_argument("--build", metavar="DIR", help="CMake build dir (sync/update/override)")
    build.add_argument("--configure", action="store_true", help="run cmake on the build dir first")
    build.add_argument("--project-dir", metavar="DIR",
                       help="project source top directory, used only when --configure has to create the build dir "
                            "(default: the lock file's directory)")

    select = parser.add_argument_group("what to lock (sync / update)")
    select.add_argument("--all", action="store_true",
                        help="update/override --branches: every package in sources, "
                             "even one a failed configure never recorded")
    select.add_argument("--all-overrides", action="store_true",
                        help="update/override: every package the overrides file names (implies --overrides)")
    select.add_argument("--prune", action="store_true",
                        help="drop entries no longer in the CMake project")

    local = parser.add_argument_group("local overrides (sync / update)")
    local.add_argument("--overrides", action="store_true", default=False,
                       help="apply source-overrides.cmake beside the lock; without it overrides are "
                            "ignored and package-lock.local.cmake is deleted")
    local.add_argument("--share", action="store_true",
                       help="also write override-resolved pins to the shared lock")

    editing = parser.add_argument_group("editing the overrides file (override command; exactly one mode)")
    editing.add_argument("--branches", metavar="REF",
                         help="set each target's GIT_TAG to REF (branch, tag, :EDITABLE, "
                              ":EDITABLE:INIT_BRANCH=x), creating missing entries")
    editing.add_argument("--editable", action="store_true",
                         help="link each target to a local clone (same as --branches :EDITABLE)")
    editing.add_argument("--init-branch", metavar="BRANCH",
                         help="branch to clone on when an empty local directory is initialized and the "
                              "ref names none (a SHA or tag; for --editable, instead of the sources "
                              "branch).  With --editable it is stored as :EDITABLE:INIT_BRANCH=BRANCH")
    editing.add_argument("--url", nargs=2, action="append", default=[], metavar=("NAME", "URL[#REF]"),
                         help="point NAME's override at URL, optionally at REF after '#'; repeatable, "
                              "one package each. URL#:EDITABLE clones URL into the chosen location")
    editing.add_argument("--remove", action="store_true",
                         help="delete the override entries of the named packages (or --all-overrides)")

    modifiers = parser.add_argument_group("override modifiers (with --branches / --url)")
    modifiers.add_argument("--local", action="store_true",
                           help="--branches only: keep the branch override in a local clone")
    modifiers.add_argument("--sources-root", metavar="DIR",
                           help="parent directory for local clones (default: csp_dev beside the lock)")
    modifiers.add_argument("--create-branch", action="store_true",
                           help="create REF in the local clone when it is missing (never pushes) "
                                "instead of skipping the package")
    modifiers.add_argument("--no-lock", action="store_true",
                           help="mark the entry '# nolock' (local lock follows the ref)")
    modifiers.add_argument("--no-initialize", action="store_true",
                           help="never clone into a missing or empty override directory: "
                                "create it and warn (also valid on sync/update)")

    skipping = parser.add_argument_group("lock-only change skipping (update)")
    skipping.add_argument("--ignore-path", action="append", default=[], metavar="PATTERN",
                          help="also treat changes touching only this repo-relative path/glob as "
                               f"lock-only (repeatable; defaults: {', '.join(DEFAULT_IGNORE_PATHS)})")
    skipping.add_argument("--no-skip-lock-commits", action="store_true",
                          help="pin branch refs to the exact branch tip, even if only lock files changed")

    check = parser.add_argument_group("check")
    check.add_argument("--allow-absolute-shared-paths", action="store_true",
                       help="accept an absolute :EDITABLE path in the shared lock (with a loud "
                            "warning) instead of failing; for site installations with a fixed layout")

    misc = parser.add_argument_group("misc")
    misc.add_argument("-h", "--help", action="help", help="show this help and exit")
    return parser
def csp():
    args = build_parser().parse_intermixed_args()
    if args.cmd == "develop":   # develop NAME(or flag)... aslias for: override --editable NAME(or flag)...
        args.cmd = "override"
        args.editable = not args.remove   # develop --remove NAME... == override --remove NAME...
    if args.cmd == "check":
        check_lock_path = os.path.abspath(args.lock)
        check_lockfile(
            check_lock_path,
            os.path.abspath(args.sources_file or os.path.join(os.path.dirname(check_lock_path), "package-sources.cmake")),
            args.allow_absolute_shared_paths,
        )
    if args.cmd != "override":
        for flag, value in (("--branches", args.branches), ("--url", args.url), ("--remove", args.remove),
                            ("--local", args.local), ("--sources-root", args.sources_root),
                            ("--no-lock", args.no_lock), ("--create-branch", args.create_branch),
                            ("--editable", args.editable), ("--init-branch", args.init_branch)):
            if value:
                sys.exit(f"{flag} is only valid with the 'override' command")
    else:
        if args.init_branch and args.remove:
            sys.exit("--init-branch doesn't apply to --remove")
        if args.editable:
            if args.branches:
                sys.exit("--editable already sets the ref; don't combine it with --branches")
            args.branches = EDITABLE_TAG + (f":INIT_BRANCH={args.init_branch}" if args.init_branch else "")
        if sum(bool(mode) for mode in (args.branches, args.url, args.remove)) != 1:
            sys.exit("override needs exactly one of --editable, --branches, --url, --remove")
        if args.local and not args.branches:
            sys.exit("--local requires --branches")
        if (args.no_lock or args.create_branch) and args.remove:
            sys.exit("--no-lock and --create-branch don't apply to --remove")
        if args.sources_root and args.remove:
            sys.exit("--sources-root doesn't apply to --remove")
        if args.url and (args.names or args.all or args.all_overrides):
            sys.exit("--url names its own package; it takes no package names, --all or --all-overrides")
        if args.remove and args.all:
            sys.exit("--remove can't take --all; use --all-overrides or package names")
        if (args.branches or args.remove) and not (args.names or args.all or args.all_overrides):
            sys.exit("override needs package names, --all (--branches only) or --all-overrides")
    if args.overrides_file:
        args.overrides = True
    if args.cmd != "override" and args.overrides_file is not None \
            and not os.path.isfile(os.path.expanduser(args.overrides_file)):
        sys.exit(f"'{args.overrides_file}' is not a file")
    using_default_build = not args.build
    build_dir = args.build or DEFAULT_BUILD_DIR
    if not build_dir:
        sys.exit("--build is required")
    if args.cmd == "sync" and (args.names or args.all or args.all_overrides):
        sys.exit("sync takes no package names; use 'update' to re-resolve")
    if args.all_overrides and args.cmd != "override" and (args.all or args.names):
        sys.exit("--all-overrides can't be combined with --all or package names")
    if args.all_overrides and args.cmd == "override" and (args.all or args.names):
        sys.exit("--all-overrides can't be combined with --all or package names")
    if args.cmd == "update" and not (args.all or args.names or args.all_overrides):
        sys.exit("update needs --all, --all-overrides or package names")

    ignore_patterns = None if args.no_skip_lock_commits else [*DEFAULT_IGNORE_PATHS, *args.ignore_path]

    lock_path = os.path.abspath(args.lock)
    global PROJECT_DIR
    PROJECT_DIR = os.path.dirname(lock_path)
    sources_path = os.path.abspath(
        args.sources_file or os.path.join(os.path.dirname(lock_path), "package-sources.cmake")
    )
    apply_overrides = args.overrides or args.all_overrides or args.cmd == "override"
    if args.overrides_file:
        overrides_path = os.path.abspath(os.path.expanduser(args.overrides_file))
    else:
        overrides_path = os.path.join(os.path.dirname(lock_path), "source-overrides.cmake")

    overlay_path = os.path.join(os.path.dirname(lock_path), "package-lock.local.cmake")

    if not apply_overrides:
        # by default nothing local applies: drop the (reproducible) overlay before any configure so
        # a build can't silently use a stale one, and say so if an overrides file is lying around
        if os.path.exists(overlay_path):
            os.remove(overlay_path)
            print(f"removed {overlay_path} (overrides not applied; pass --overrides to apply them)")
        if os.path.exists(overrides_path):
            print(f"  {os.path.basename(overrides_path)} present, not applied (pass --overrides to apply it)")

    build_lock_path = os.path.join(build_dir, "cpm-package-lock.cmake")
    should_configure = args.configure or (
            using_default_build and (not os.path.isdir(build_dir) or not os.path.exists(build_lock_path))
    )
    if should_configure:
        clear_unreachable_pins(lock_path)
        if os.path.exists(os.path.join(build_dir, "CMakeCache.txt")):
            cmake_cmd = ["cmake", "-DCPM_INCLUDE_ALL_IN_PACKAGE_LOCK=ON", build_dir]
        else:
            source_dir = os.path.abspath(args.project_dir or os.path.dirname(lock_path))
            print(
                f"  No build in directory {build_dir}.  Creating a new one from {source_dir}, but its deps\n"
                f"  could differ from your production build.  Provide your build dir as --build BUILD_DIR\n"
                f"  if build options can change dependencies, and avoid --prune on a generic build."
            )
            if args.prune:
                print("  WARNING: --prune with a generic build deletes entries your other configurations may need.")
            cmake_cmd = ["cmake", "-S", source_dir, "-B", build_dir, "-DCPM_INCLUDE_ALL_IN_PACKAGE_LOCK=ON"]
        print("  " + " ".join(cmake_cmd))
        if subprocess.run(cmake_cmd).returncode != 0:
            sys.exit("cmake configure failed")

    build_lock_entries = parse_declarations(read_text(build_lock_path))
    if not build_lock_entries:
        sys.exit(
            "no entries in the build dir's cpm-package-lock.cmake "
            "(configure with CPM_INCLUDE_ALL_IN_PACKAGE_LOCK=ON, or pass --configure)"
        )

    sources_original = read_text(sources_path)
    sources_text = sources_original
    source_entries = parse_declarations(sources_text)
    lock_entries = parse_declarations(read_text(lock_path))
    guard_override_entries = parse_declarations(read_text(overrides_path))  # always: keeps local URLs out of sources
    override_entries = guard_override_entries if apply_overrides else {}
    for name, block in guard_override_entries.items():
        if is_editable(block):
            if not extract_field(block, "GIT_REPOSITORY"):
                sys.exit(f"override for {name}: :EDITABLE needs the source path in GIT_REPOSITORY")
            if is_nolock(block):
                print(f"  {name}: '# nolock' has no effect on an :EDITABLE override")
    previous_local_entries = read_previous_local_entries(overlay_path) if apply_overrides else {}
    local_pins = {}  # {name: sha}: overridden packages' own pins, for the local lock only (unless --share)

    # 1. merge new packages into sources. Real entries win; stubs are replaceable.
    for package_name, block in build_lock_entries.items():
        existing = source_entries.get(package_name)
        override = guard_override_entries.get(package_name)
        override_repo = extract_field(override, "GIT_REPOSITORY") if override else None
        if override_repo and extract_field(block, "GIT_REPOSITORY") == access_url_for(package_name, override_repo):
            # the build used the local override URL: never copy that into sources
            if existing is None or is_stub(existing):
                print(f"  {package_name}: build used the override URL; add its real entry to sources by hand")
            continue
        if existing is not None and not is_stub(existing):
            continue  # real entry: user's, never touched
        if existing is not None and is_stub(block):
            continue  # stub replacing stub: nothing to gain
        if existing is not None:
            sources_text = sources_text.replace(existing, block)
            print(f"  {package_name}: stub in sources replaced with real entry")
        else:
            sources_text = (sources_text or SOURCES_HEADER).rstrip("\n") + f"\n\n# {package_name}\n{block}\n"
            print(f"  {package_name}: added to sources ({extract_field(block, 'GIT_TAG')})")
        source_entries[package_name] = block

    # `override`: edit the overrides file now that source_entries is complete.  Packages it wrote
    # are initialized below and re-locked locally (the shared lock only with --share).
    edited, creates = {}, {}
    if args.cmd == "override":
        edited, creates = apply_override_edits(args, overrides_path, source_entries, lock_entries,
                                      initialize=not args.no_initialize)
        override_entries = parse_declarations(read_text(overrides_path))
    clone_urls = {name: url for name, url in edited.items() if url}

    # initialize local-path overrides: every :EDITABLE one, plus whatever `override` just wrote
    # (a populated directory is never touched, only checked).  After the merge above, so
    # source_entries is complete.
    for name, block in override_entries.items():
        repo = extract_field(block, "GIT_REPOSITORY")
        if not repo:
            continue
        if is_editable(block) or (name in edited and local_dir(access_url_for(name, repo))):
            init_local_override(name, block, source_entries.get(name) or lock_entries.get(name),
                                clone_urls.get(name), initialize=not args.no_initialize,
                                check_branch=name in edited, create_ref=creates.get(name))

    # prune packages that left the CMake project
    all_known_packages = list(dict.fromkeys([*source_entries, *lock_entries]))
    for package_name in [name for name in all_known_packages if name not in build_lock_entries]:
        if args.prune:
            print(f"  {package_name}: no longer in project, pruned")
            source_entries.pop(package_name, None)
            lock_entries.pop(package_name, None)
            sources_text = STRIP_BLOCK_RE.sub(
                lambda match: "" if match.group(1) == package_name else match.group(0),
                sources_text,
            )
        else:
            print(f"  {package_name}: not in this configure, keeping (use --prune to drop)")
    sources_text = re.sub(r"\n{3,}", "\n\n", sources_text)

    local_refresh = set()  # re-pin these in the local lock only
    if args.cmd == "override":
        local_refresh = set(edited)
        packages_to_refresh = set(edited) if args.share else set()
    elif args.all_overrides:
        packages_to_refresh = {name for name in override_entries if name in source_entries}
        for name in override_entries:
            if name not in source_entries:
                print(f"  {name}: in the overrides file but not in sources, ignored")
        if not packages_to_refresh:
            print("  --all-overrides: no overridden packages to update")
    else:
        packages_to_refresh = set(source_entries) if args.all else set(args.names)
    unknown_packages = (packages_to_refresh | local_refresh) - set(source_entries)
    if unknown_packages:
        sys.exit(f"unknown package '{next(iter(unknown_packages))}'")

    # 2. lock what is unpinned (in sources, not in lock), nolock entries, and anything update was asked for
    output_lines = [LOCK_HEADER]
    ordered_packages = dict.fromkeys([*source_entries, *lock_entries])
    for package_name in ordered_packages:
        previous_lock_block = lock_entries.get(package_name)
        in_sources = package_name in source_entries
        nolock = in_sources and is_nolock(source_entries[package_name])
        editable = in_sources and is_editable(source_entries[package_name])
        unpinned_lock = (previous_lock_block is not None and not is_sha_pin(previous_lock_block)
                         and not is_editable(previous_lock_block))
        needs_lock = in_sources and (
                previous_lock_block is None
                or nolock  # regenerated every run: cheap, and a newly added marker takes effect
                or editable  # same: passed through as written
                or unpinned_lock
                or package_name in packages_to_refresh
        )
        override_block = override_entries.get(package_name)
        # Shared lock: resolved from sources as if there were no overrides, unless --share.  A nolock
        # override or nolock sources never influence the shared pin; they are passed along only so
        # the status line can describe the local lock.
        shared_override = override_block if (
                args.share or nolock or (override_block and is_nolock(override_block))) else None
        if shared_override and is_editable(shared_override):
            if args.share:
                print(f"  {package_name}: :EDITABLE override is local only; not shared "
                      f"(shared lock is pinned from sources)")
            shared_override = None
        if in_sources and unpinned_lock and not nolock:
            print(f"  {package_name}: lock entry has no SHA but sources has no '# nolock'; pinning it")
        if needs_lock:
            block = lock_block(
                package_name,
                source_entries[package_name],
                previous_lock_block,
                ignore_patterns,
                shared_override,
            )
        else:
            block = previous_lock_block  # already locked: untouched
        # Local lock: an overridden package keeps its own pin, resolved from the override and written
        # only to the overlay.  (With --share the shared block above already is the override's pin.)
        if (in_sources and apply_overrides and not args.share and not nolock and override_block
                and not is_nolock(override_block) and not is_editable(override_block)
                and override_differs(package_name, source_entries[package_name], override_block)):
            previous_local = previous_local_entries.get(package_name)
            if (previous_local is None or not is_sha_pin(previous_local)
                    or package_name in packages_to_refresh or package_name in local_refresh):
                local_block = lock_block(
                    package_name,
                    source_entries[package_name],
                    previous_local or previous_lock_block,
                    ignore_patterns,
                    override_block,
                    scope="local",
                    )
                local_sha = extract_field(local_block, "GIT_TAG") if local_block else None
                if local_sha and COMMIT_SHA_RE.match(local_sha):
                    local_pins[package_name] = local_sha.lower()
            else:
                local_pins[package_name] = extract_field(previous_local, "GIT_TAG").lower()
        if block is None:
            continue  # stub with no prior pin: leave it out of the lock
        output_lines.append(f"# {package_name}\n{block}\n\n")

    any_change = False
    if sources_text != sources_original:
        any_change |= write_if_changed(sources_path, sources_text)
    any_change |= write_if_changed(lock_path, "".join(output_lines))
    any_change |= write_overlay(overlay_path, lock_path, override_entries, source_entries, local_pins)
    if not any_change:
        print("up to date")


if __name__ == "__main__":
    csp()