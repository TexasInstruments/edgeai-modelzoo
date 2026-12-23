#!/bin/bash

# Copyright (c) 2018-2021, Texas Instruments
# All Rights Reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# * Redistributions of source code must retain the above copyright notice, this
#   list of conditions and the following disclaimer.
#
# * Redistributions in binary form must reproduce the above copyright notice,
#   this list of conditions and the following disclaimer in the documentation
#   and/or other materials provided with the distribution.
#
# * Neither the name of the copyright holder nor the names of its
#   contributors may be used to endorse or promote products derived from
#   this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
# FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
# DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
# SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
# CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
# OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
# OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.


########################################################################
# rebase on main branch - do this manually if needed
# ./packaging/_run_merge_changes.sh


########################################################################
VERSION_INP=${1:-"11.2.16"}
GIT_BRANCH=${3:-"r11.2.16"}
MODELSHORTLIST_INP=${2:-"120"}
MODELS_DOWNLOAD_FOLDER="11_02_00" #$(python3 version.py --delimiter=_)

if [[ -z "$VERSION_INP" ]]; then
    echo "Error: VERSION_INP expected as first argument - is empty or not set." 
    exit 1
fi

########################################################################
if [[ -n "$VERSION_INP" ]]; then
    echo "VERSION_INP=${VERSION_INP}"
    version_from_file=$(python3 version.py)
    if [[ "$VERSION_INP" != "$version_from_file" ]]; then
        echo "Error: VERSION_INP=${VERSION_INP} does not match version from version.py=${version_from_file}"
        exit 1
    fi
fi

if [[ -z "$MODELSHORTLIST_INP" ]]; then
    echo "Error: MODELSHORTLIST_INP expected as second argument - is empty or not set." 
    exit 1
fi

# create .link files for model files (with the version information from version.py)
directory_prefix="models"
dest_url="http://software-dl.ti.com/jacinto7/esd/modelzoo/${MODELS_DOWNLOAD_FOLDER}/${directory_prefix}/"
echo "Creating model links with destination URL: dest_url=${dest_url}"
sleep 5
python3 ./packaging/create_models_links.py --dest_url=${dest_url}


########################################################################
# remove all Git LFS objects (every path LFS tracks in history) from the branch, using git filter-repo.
# DRY_RUN=1 ./packaging/run_make_release.sh ... only prints what would be done.
DRY_RUN=${DRY_RUN:-1}
LFS_POINTER_LINE='version https://git-lfs.github.com/spec/v1'
POINTER_BLOBS_FILE=$(mktemp)
LFS_PATHS_FILE=$(mktemp)

# 1. blobs on the branch (any commit) whose content is an LFS pointer file
#    (pointers are ~130 bytes, so only small blobs are checked)
git rev-list --objects "$GIT_BRANCH" | awk 'NF>=2{print $1}' | sort -u \
    | git cat-file --batch-check='%(objectname) %(objecttype) %(objectsize)' \
    | awk '$2=="blob" && $3<1024{print $1}' \
    | while read -r sha; do
        if git cat-file -p "$sha" | head -n 1 | grep -qx "$LFS_POINTER_LINE"; then
            echo "$sha"
        fi
    done > "$POINTER_BLOBS_FILE"

# 2. every path, in every commit of the branch, whose blob is one of those pointers.
#    'git rev-list --objects' lists each blob once with a single path, so files that share
#    a pointer blob (e.g. two models with identical pointer content) would be missed. Scan trees instead.
git rev-list "$GIT_BRANCH" | while read -r commit; do
        git ls-tree -r "$commit"
    done \
    | awk -F'\t' -v f="$POINTER_BLOBS_FILE" 'BEGIN{while ((getline s < f) > 0) ptr[s]=1}
          { split($1, meta, " "); if (meta[3] in ptr) print $2 }' \
    | sort -u > "$LFS_PATHS_FILE"
rm -f "$POINTER_BLOBS_FILE"
LFS_PATH_COUNT=$(wc -l < "$LFS_PATHS_FILE")

if [[ "$LFS_PATH_COUNT" -eq 0 ]]; then
    echo "No Git LFS paths found; nothing to remove from branch ${GIT_BRANCH}."
    rm -f "$LFS_PATHS_FILE"
else
    echo "Removing ${LFS_PATH_COUNT} Git LFS paths from history of branch ${GIT_BRANCH}"
    sleep 5
    if [[ "$DRY_RUN" == "1" ]]; then
        echo "DRY RUN: git filter-repo --invert-paths --paths-from-file ${LFS_PATHS_FILE} --refs ${GIT_BRANCH} --force"
    else
        # leftover metadata from an earlier interrupted filter-repo run makes it fail with an AssertionError
        FILTER_REPO_DIR="$(git rev-parse --git-dir)/filter-repo"
        if [[ -d "$FILTER_REPO_DIR" && -n "$(ls -A "$FILTER_REPO_DIR" 2>/dev/null)" ]]; then
            echo "Found leftover git filter-repo metadata: ${FILTER_REPO_DIR}"
            read -r -p "Delete ${FILTER_REPO_DIR} before continuing? [y/N] " answer
            if [[ "$answer" =~ ^[Yy]$ ]]; then
                rm -rf "$FILTER_REPO_DIR"
                echo "Deleted ${FILTER_REPO_DIR}"
            else
                echo "Not deleted. Aborting without changing the branch."
                rm -f "$LFS_PATHS_FILE"
                exit 1
            fi
        fi
        git filter-repo --invert-paths --paths-from-file "$LFS_PATHS_FILE" --refs "$GIT_BRANCH" --force
        filter_status=$?
        rm -f "$LFS_PATHS_FILE"
        if [[ $filter_status -ne 0 ]]; then
            echo "Error: git filter-repo failed with status ${filter_status}"
            exit $filter_status
        fi
    fi
fi
