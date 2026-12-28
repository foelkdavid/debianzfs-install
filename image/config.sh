#!/usr/bin/env bash
# Source from the image builder; keep Git state in the disposable build cache.

prepare_config_source() {
    local version=$1 destination=$2
    local repository=${3:-https://github.com/foelkdavid/debianzfs-config.git} commit
    if [[ ! $version =~ ^[[:alnum:]][[:alnum:]._/-]*$ || $version == *..* ]]; then
        printf 'Invalid CONFIG_VERSION: use a config tag, commit, or latest.\n' >&2
        return 2
    fi
    if [[ ! -d $destination/.git ]]; then
        git clone --no-checkout "$repository" "$destination" || return
    else
        git -C "$destination" remote set-url origin "$repository" || return
    fi
    if [[ $version == latest ]]; then
        git -C "$destination" fetch --no-tags origin main || return
        commit=$(git -C "$destination" rev-parse --verify 'FETCH_HEAD^{commit}') || return
    elif [[ $version =~ ^[[:xdigit:]]{40}$ ]]; then
        if ! git -C "$destination" cat-file -e "$version^{commit}" 2>/dev/null; then
            git -C "$destination" fetch --no-tags origin "$version" || return
        fi
        commit=$(git -C "$destination" rev-parse --verify "$version^{commit}") || return
    else
        # Keep newly fetched tags available offline, even after switching pins.
        local ref="refs/tags/${version#refs/tags/}"
        git check-ref-format "$ref" || return
        if ! git -C "$destination" show-ref --verify --quiet "$ref"; then
            git -C "$destination" fetch --no-tags origin "$ref:$ref" || return
        fi
        commit=$(git -C "$destination" rev-parse --verify "$ref^{commit}") || return
    fi
    git -C "$destination" checkout --detach --force "$commit" || return
    git -C "$destination" clean -ffdx || return
    printf 'Using DebianZFS config %s (%s).\n' "$version" "$commit"
}
