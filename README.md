# CSP
CMake Super-Projects.  Powered by [CPM](https://github.com/cpm-cmake/cpm.cmake)
D.S. Leonard, 2026, MIT with attribution

Drop-in  "one-liner" git-submodule replacement: An in-tree-wrapper to modern CPM subproject management for C++, providing fixed submodule-like linked source paths, with an added transitively-swappable-dependency manifest with branch-tracked locking and overrides functionality,  multi-build file locking, mixed  DOWNLOAD_ONLY calls, and instant super-project multi-repo git development (especially with Clion)

**This is ALPHA, anything may change, even the name and URL, and I may force push, but it works for me. Reports are appreciated***  

The original CPM.cmake managed by Lars Melchior, is included with this from: https://github.com/cpm-cmake/cpm.cmake

CSP provides the wrapper for submodule drop-in replacement, in-place build, source directory linking, sha-locking for branch tracking, and parallel build compatibility(mutexes).

Uses download-only by default (options may come), so its compatible with your existing submodule build structures. P stands for project.  It's a break from CPM naming and some "package" naming history is kept (lockfile and CPM options). 

**S stands for Super, not sub**: because the super-power is having ability to swap all transitive deps out from a Super-Project's manifest file, and because unlike submodules and subtrees, a project we add to our own is not frozen to the sub-dependencies it was committed, with because the Super-Project keeps control!  Linguistic note: a subproject is a subproject, a super project is a super project, and all CSP projects are Super Projects (capitalized)


## Installation:
This is the project manager so you can't project manage it, maybe a cookie cutter someday lol.
(or better, something like https://github.com/DSLeonard-coding/DSLeonard-pylaunch) \

From your project's root just do this to copy in the files:
```
wget -qO- https://raw.githubusercontent.com/DSLeonard-coding/CSP/master/install.sh | sh && . "$HOME/.local/bin/env"
```

## CMake Configuration and use:

in your CMakeLists.txt just do this to load it:
```
include(cmake/CPM/CSP.cmake)
```

Then just load a dependency project, Ex, other userful .cmake files included in DSLeonard-cmake:

```
csp_get_project( DSLeonard-cmake_SRC https://github.com/DSLeonard-coding/DSLeonard-cmake master)
```
and you get the directory in \<NAME>_SOURCE_DIR to use as needed. For example:
```
if(TARGET "DSLeonard-cmake")
  add_subdirectory(${DSLeonard-cmake_SRC_SOURCE_DIR}) 
endif
```
That version wraps CPM's DOWNLOAD_ONLY option, and has some advantages because it works with non-project (no CMakeLists.txt) directories, and it's easier to control variables for the add_subdirectory call, but you can do the add_subdirectory
in one step (and still set variables) with:

```
csp_add_project( DSLeonard-cmake https://github.com/DSLeonard-coding/DSLeonard-cmake master OPTIONS "SOMEVAR VALUE")
```
or for ssh access (for **private repos**) use the git syntax:
```
csp_add_project( DSLeonard-cmake git@github.com:DSLeonard-coding/DSLeonard-cmake master OPTIONS "SOMEVAR VALUE")
```
(In the future I hope to auto-switch to ssh when needed, so the syntax won't need to change, but there are some difficulties with implementing that. )


The two commands (get and add versions) are identical, except the former passes `DOWNLOAD_ONLY YES`to CPM, where the latter simply calls add_subdirectory automatically, but only the first time it is requested, automatically avoiding duplicate call errors without the need for the conditional guard. **Unlike with direct, CPM, you _can_ mix use of these for the same project name, even when using lock files!** Notably csp_add_project loses access to variables that are PARENT_SCOPE in the add_subdirectory call, but you can only do that from one place anyway, even with git-submodules. (future possibilities exist).

They both provide the resolved source directory in \<NAME>_SOURCE_DIR, and the latter provides the binary build directory (second parameter to add_subdirectory) in \<NAME>_BINARY_DIR, where \<NAME> is the first argument to csp_get_project. 

 
**If you need to fix the path (to where you had your submodule for example)** see [explicit path parameter](#explicit-path-parameter-and-migrating-from-submodules) below.

For the particular project in the example, the add_subdirectory does nothing of value, and I just use the resulting source variable like this:
```
#example usage of source path:
set(DSL_CMAKE_PATH "${DSLeonard-cmake_SOURCE_DIR}/cmake/DSL/")
include("${DSL_CMAKE_PATH}/cern/Geant4_Target.cmake")
```

- The branch can be a tag, sha, or any ref, but it's more flexible to set a branch and use [locking](#branch-tracking-lock-updating-and-local-overrides) to point to a commit.
- The first parameter is the name.  The important thing is that all projects that include the subproject agree on the name. They don't have to agree on the source or even reference, but the name associates them.  Convention is to use the cmake project name in CMakeLists.txt.

- By default, the sources go in `deps/`.  For example:  `deps/DSleonard-cmake`
- Even if a lower project has a CSP  dep it will go in the top level dependencies, but be sym-linked to all.
- Deps that are not themselves CSP or CPM enabled should still work fine, but will use their own build directories, usually in your build directories.
- Non-CPM deps from any git repo also work fine.  You will just get the files in deps/my_deps, and the path to them.
- See full CPM documentation.

To lock deps to the tips of their branches:
```
csp update --all
```

To get editable (but still source-tree-linked) clones of all sub repos, manageable from CLion:
```
csp develop --all
```
see [CLI ...(etc)](#csp-cli-branch-tracking-lock-updating-developing-local-overrides-etc) below for more on locking and overrides. 



<!-- START doctoc generated TOC please keep comment here to allow auto update -->
<!-- DON'T EDIT THIS SECTION, INSTEAD RE-RUN doctoc TO UPDATE -->
<!---toc start-->

- [Motivation and Overview](#motivation-and-overview)
- [Core CPM features inherited:](#core-cpm-features-inherited)
- [CSP features](#csp-features)
- [Explicit path parameter and migrating from submodules.](#explicit-path-parameter-and-migrating-from-submodules)
- [Explicit source directories](#explicit-source-directories)
- [Optional Variables and passthrough arguments to CPM/FetchContent/ExternalProject_Add() and add_subdirectory()](#optional-variables-and-passthrough-arguments-to-cpmfetchcontentexternalproject_add-and-add_subdirectory)
- [In-tree Developing overrides](#in-tree-developing-overrides)
- [Branch, tracking, lock-updating, and local overrides.](#branch-tracking-lock-updating-and-local-overrides)
  - [Quick Use](#quick-use)
  - [package-sources.cmake: Repos, branch-following, pinning and more.](#package-sourcescmake-repos-branch-following-pinning-and-more)
  - [Overrides](#overrides)
  - [#nolock and circular deps](#nolock-and-circular-deps)
  - [Editable and Non-git Sources](#editable-and-non-git-sources)
- [Different calls, same repo:](#different-calls-same-repo)

<!-- END doctoc generated TOC please keep comment here to allow auto update -->
<!-- DON'T EDIT THIS SECTION, INSTEAD RE-RUN doctoc TO UPDATE -->


## Motivation and Overview
CPM does most of the work here, but CSP adds fixed symlink paths relative to each dependency tree individually, and improved branch-following and sha updating.   The first part is a mixed blessing.  For modularity and simplified installs, it's better not to have tight coupling between the directory structures of your projects and their dependencies, which is generally the cmake philosophy.  But a) not everything you want to include is even cmake-based and b) not everything is ideal.    **By fixing symlinks to sources within each dependency we create a stable source layout that matches any legacy submodule layout, or any non-cmake needs, and reduce headache of distributing a directory variable to everything that needs it.** 

For what it's worth, CPM is relatively new, around 2019, based on cmake FetchContent that only arrived in 2018.

## Core CPM features inherited:
- Auto-download of dependencies at cmake configure time, including any recursive submodules of deps.  
- No submodule updates to forget when switching branches, because the build system does it.
- Provides transitive dependency handling, locking(reproducible deps per commit), and overrides, without duplication or multiple versions of deps.
- Like submodules, can pull from any kind of source, doesn't have to be cmake or CPM. 

## CSP features
- One line configuration per repo. 
- Supports in-tree build/devel workflow.
- Optional explicit destination paths allow drop-in replacement for git submodules without changing any directory structure.  **Ie all your symlinks or script references to the source still work!!** (only exceptions are rare commands that can't follow symlinks).
- **Super Power: `csp develop \<project specifiers>` auto clones editable overrides on first use.**
- Sources are only downloaded once, to top-level deps/\<NAME> by default (or ${CSP_REPOS_DIR} if defined), duplicates are symlinked.
- Along with accompanying scripts, provides follow-branches, relock-commits-to-sha, workflow for transitive/duplicate deps. (IE commits lock dependencies to specific git sha's, but between commits you can auto-update those shas along the branch: inspired by uv lockfiles but also by `git submodules update --remote --recursive`)
- Set "GIT_TAG" to :EDITABLE for local file (not git-fetch) sources. (CPM does also support editable overrides through -DCPM_\<NAME>_SOURCE=path.)
- Auto-handles/creates .gitignore entries of dependency directories.
- Supports Multi-build environments like Clion, with single download (arranges mutex to control concurrent access to CPMAddPackage to avoid git conflicts).
- Allows mixed use of DOWNLOAD_ONLY CPM option for the same NAME.


## Explicit path parameter and migrating from submodules.

You can set the source path that your project expects to see the source in explicitly by adding an extra DIR parameter to csp_get_project. like this: 

```
csp_get_project( 
      DSLeonard-cmake 
      https://github.com/DSLeonard-coding/DSLeonard-cmake 
      master 
      DIR "DSLeonard-cmake"
      )
```
It takes either an absolute path or a path relative to the CMakeLists.txt that made or outsourced the call (`\$\{CMAKE\_CURRENT\_SOURCE\_DIR}`). Each project in the dep chain can set its own, and each will get a link to the source at that location.  In all cases, the source will exist at the `\$\{\<NAME\>_SOURCE_DIR}` location returned.  With explicit paths, you can just set where you want a symlink to be so that it aligns with your project structure.  



Alternatively you can set a per-project dependency directory with 
```
set(CSP_${PROJECT_NAME}_REPOS_DIR  "somepath"
```
and you will get symlinks to all your deps in there.  This replaces the default of deps/   For the top level project this is equal to `CSP_REPOS_DIR` by default, and the real source is installed there, not a symlink.

The code refuses to replace a populated directory, so if migrating from a submodule you first must git submodule deinit and git rm the directory, before loading the code there with csp_get_project. 


## Explicit source directories
The explicit path mechanisms to csp_get_project tell where to link sources into the source trees, but you can also separately control where the real sources live.  Set all of these before calling csp_get_project().

CSP also provides the `${CSP_REPOS_DIR}` CACHE variable that defines a single directory where all your sources can be found.  By default, this is deps/. 

```
set(CSP_REPOS_DIR "/some/path" CACHE PATH "Where csp_get_project stores real clones")
```

This is not the same as `CPM_\<NAME>_SOURCE` which defines an override directory.  That still works, but csp manages overrides through the `csp CLI app and manifest files`.



## Optional Variables and passthrough arguments to CPM/FetchContent/ExternalProject_Add() and add_subdirectory()

Because csp_add_project is a function, your variables are not in scope when add_subdirectory is called.  CPM has an option called OPTIONS that csp_add_project passes through, and it takes a list of pairs of NAME VALUE and sets VALUE to the variable NAME before calling add subdirectory.  Because CSP now allows mixed calls for DOWNLOAD_ONLY, it can be easier just to use csp_get_project, and o the add_subdirectory call yourself.

As discussed elsewhere the scripts accept `\$\{CSP\_\$\{PROJECT_NAME\}\_REPOS_DIR\}` (defined before calling csp_get_project, defines where all deps will be included or linked for this project).  
Default is `deps/`,   Also    `\$\{CSP\_REPOS_DIR}` defines where the real sources will exist or download to when called as the top project.  They will still be linked to `\$\{CSP\_$\{PROJECT_NAME}\_REPOS_DIR}` or the explicit DIR option for all projects. 

Extra parameters to csp_get_project pass through to CPM, which passes through extra parameters to `FetchContent_populate()` which further passes to `ExternalProject_Add()`.  It's turtles all the way down.  




## csp project-manage CLI: Branch tracking, lock-updating, developing, local overrides, etc...

CSP comes with a very flexible value-added project manager utility for  for updating locks along branches and/or applying local overrides.  Most of this is provided by the csp applet, although support for the overrides is needed in the wrapper, for two reasons: 1)  CPM can only read one lock file, and needs to be told which one when overrides are active. 2) Switching overrides on and off can switch repo sources, and FetchContent and CPM  don't modify the origin in the already cached repo, so the wrapper has to. The alternative for 1) is we'd have to temporarily modify the shared lock file with local overrides, which would result in unintentional lock commits.

The system uses four primary files, but only two should be user edited.  The term package is used only for CPM file-name compatibility. These are:

User edited manifests:  
- **package-sources.cmake** :  Shared (commited)  urls, branches, and pins used for shared lock updates.
- **source-overrides.cmake** : Manifest to create local(unshared) overrides for the same for development. Urls can include file:///path/to/repo or relative/path/to/repo.  The file source-overrides.cmake itself can be shared are there are powerful use cases with [:EDITABLE](#editable-and-non-git-sources)

Auto Generated lock files:  
- **package-lock.cmake** :  The shared (on git) lock file. This is the law of what dependencies to use when someone checks out a commit. 
- **package-lock.local.cmake** :  The lock file used when/if local overrides are active. Add it to .gitignore.

You'll also want to .gitignore .csp_build/ , the throw-away build directory.

The shared lock file gets a checksum stamp and the CSP wrapper validates it.  If the stamp changes, local locks are disabled until updated again.  This means if you check out a new branch, you always get its locks until you re-apply overrides. 

### Quick Use

Normal usage is, do this: 
```
csp sync 
```
to add any new subproject to your package-sources.cmake, and make an initial pin in the lock.  
For the first time run this is not different from:
```
csp update --all
```
The difference is that sync will not touch existing locks, and update always updates locks of branch-ref sources to the tip of the branch, with the exception that if the tip only differs (diffs) by lockfiles, it does not update.  Instead of `--all` you can specify a list of subproject names to update.

After running either, you can edit your sources in package-sources.cmake to determine behavior of future lock updates.

This uses a throw-away cmake build directory by default for convenience.  If you need your real cached build because options impact what dependencies get pulled in, then you can specify it with --build \<build_dir>, and you can explicitly specify --configure to run a configure on it before resyncing.   The throw-away build does this by default the first time. 

### package-sources.cmake: Repos, branch-following, pinning and more.

In `package-sources.cmake`. you can edit what repo will be published in the public lock file to find each subproject.
Presently it can be `https://server/Group/project` or git format: `git@server:Group/project`.  In the future hopefully the option will be auto determined.   

You can edit the git reference used to find the source, the GIT_TAG field.

For GIT_TAG you can write a branch, tag or sha.   When you lock (with update) [normally](#nolock-and-circular-deps) all three will be resolved to a specific sha, but a branch will be resolved to the last sha on the tip, allowing you to easily relock to the latest commit before committing your work.

### Overrides 
You can develop with local overrides by creating a source-overrides.cmake.  You can make one just by copying and editing the package-sources.cmake.  If there is a subproject you don't want to override, it's better to remove them from the source-overrides.cmake, and they will follow your shared locks.

You can also create the file and update override locks with, for example:
```console
csp override --branches develop --all
```
Which will include all subprojects in the override and override them all to their develop branches.
Alternatively specify desired project names, space separated.

Or create url/branch overrides for individual projects:
```console
csp override --url \NAME> <URL>#branch
```
Where url can be git, https, file:/// or "some/relative/path"

And you can remove one with:
```console
csp override --remove \<package-spec>
```

Then relock to the latest tips with:
```console
csp update --all --overrides 
```

This will create the local lock file and CSP will automatically detect and use it, unless the shared lock file gets changed by something else, like a checkout.  Then it reverts back to the shared locks until you `update --overrides` again.  If new subprojects are added to the project, you can copy in overrides by hand 

Without --share, the two locks are independent. The shared lock is always updated from package-sources.cmake as if there were no overrides, so one run keeps it fully maintained. Each overridden subproject also gets its own lock, resolved from the override and written only to package-lock.local.cmake. Those local locks are kept between runs: sync --overrides leaves them alone, and only update NAME --overrides (or --all-overrides) re-resolves them. Editing source-overrides.cmake does not invalidate them. Run update NAME --overrides when you want the new target.

There are flexible tools for using and syncing your overrides. 

You can override any or all of the following: 
- branch or pinned reference
- repo location including `file:///path/to/git/repo`
- presently access method (https vs git although auto-fallback may appear in the future)
- nolock, see [the section on this](#nolock-and-circular-deps) below.  This allows unlocked branches.

Note:
- SOURCE_DIR: The location the source will go, may leak into lock files, but is not used by CSP projects.  
CSP considers the tree attachment locations to be part of the build configuration, not package management.
This could be used by pure CPMAddPackage projects though and may be useful for that.  But CSP may intercept that in the future, as this is not a well-defined area of behavior yet.

Simply adding the --share option:
```console
csp update --all --share --overrides  
```
will write the override-driven locks to both the local and shared lock files.  The idea here is that you are planning to merge the dependency's branch back into master and push it anyway, so once you merge and push, the locks will already be reachable and valid locks from the shared target branch.  So this workflow allows you to preemptively lock before pushing the dependencies.  The normal update without --overrides, will only lock from shas that are presently available on the remote repo.  A run without --overrides deletes package-lock.local.cmake, so persisted local pins are lost.

A related workflow would be to switch your source-overrides to master, but still pointed at a local git for the dep, so you can lock real master commits after merging but before pushing. 

There is also a convenience flag to specify all overridden subprojects for update:
```console
csp update --all-overrides   
```
`--all-overrides` implies --overrides but says to update the overridden subprojects.  It works with or without `--share`.


### #nolock and circular deps
Adding #nolock  after a branch reference (with a space in between) will prevent it from being locked in the lock file.   This means whoever checks out your commit will not get a deterministic commit for that dependency.  They will get the latest commit at the time they check it out.  This is not usually desirable for reproducibility. But it can have uses.  For example if you have a library that downloads a demo that uses it.  The library does not actually depend on the demo, and using an un-locked reference avoids the chicken-and-egg problem of which subproject locks first.  You can't commit until after you've locked, and you can't publish a lock without committing.  So publish a branch lock of the demo in the library, commit and push, and the demo locks your commit.  This has to be done carefully though, because subprojects don't use their own locks for their own deps.  in fact in CSP, a subproject referencing the parent will get a direct link to the parent.  But if you run a fresh cmake inside the subproject, then it downloads with its own locks.

With `#nolock` after a branch in source-overrides, you can keep a dep completely free to pull from the latest branch at configure time, and CSP should (needs testing) force CPM's cache to update these.  This could be useful during development to reduce locking burden, but probably only if you are planning on squashing the branch later, because it will create non-reproducible commits generally.  Unless you're squash-merging, it's probably better not to do this.

An example of a creative use is to simply add #nolock in your overrides while still pointing to the remote repos.  This will checkout all your sub-projects on the tip of their branch.  Then you can develop all your sub-repos inside the tree of your top repo while advancing commits manually. You can manually checkout a branch inside any of them anyway, but this could maybe save a step.  

### Editable and Non-git Sources

For in-tree development, use csp develop (below), or overrides with local branches, with or without # nolock."

By having this:
```
GIT_TAG :EDITABLE
```
in either your  `source-overrides.cmake` or `package-sources.cmake` (usually less sensible than the first), you set the source to an editable local file source, symlinked into the default or selected location in the source tree.  The GIT_REPOSITORY field in that case provides the source directory either as a standard path string, absolute or relative (relative to ${CMAKE_SOURCE_DIR}), or as a file:///your/absolute/path  URI style entry.  Relative `file:`  syntax is not accepted because it's not interchangeable ble with a branch selection anyway.  Just use "my/relative/path" instead.  "~/your/path" also works, but only for overrides. 

:EDITABLE propogates to the local lockfile but --share does not send it to the shared lock file.  You will get the resolved shared lock there still. Explicit :EDITABLE does work from package-sources.cmake (shared manifest), with relative paths.  It fails `csp check` with absolute paths unless --allow-absolute-shared-paths is specified. 

You can also add a branch to use to initial clone the editable with `:EDITABLE:INIT_BRANCH=\<BRANCH>`
Finally you can add editable entries using the cli, as shown above:

### Easy editable mode with `csp develop`
```console
csp override --editable \<package-spec> --init-branch=\<BRANCH>
```
The --init-branch is optional if a branch can be found from the manifests.  

override --editable can be aliased with just `develop` as in
```console
csp develop \<package-spec>
```
making
```console
csp develop --all
```
the God-mode developing option.  But God-like powers come with responsibility.  You get live contents in your build, and that may not be what you commit.  `csp check`  will warn of this before committing.
```plantuml
csp develop --remove NAME 
```
removes an editable from the manifest (not its clone).

Clones go in csp_dev/\<NAME> where csp_dev is beside the lock file (project root).  


## Different calls, same repo:

CPM cannot mix DOWNLOAD_ONLY YES calls with normal (implicit add_subdirectory) calls to the same repo NAME.  CSP can. It wraps the calls through different subproject names internally but translates locking/directories and variables to the user.

The first call (and locks or overrides) will determine the download URL and tag.  The first csp_add_project call will set the options.

---
This project was made and launched using the [dsleonard-pylauch](https://github.com/DSLeonard-coding/dsleonard-pylaunch.git) cookie cutter.  To launch your own just do:
```bash
uvx cookiecutter https://github.com/DSLeonard-coding/dsleonard-pylaunch.git
```