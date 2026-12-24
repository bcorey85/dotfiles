# Sourced by the install scripts that fetch release files. Needs print.sh.

# Fails, naming both hashes, when the file's SHA-256 is not the expected one.
verify_sha256() {
  local file="$1" expected="$2" actual
  # macOS has shasum, not sha256sum
  if command -v sha256sum &>/dev/null; then
    actual=$(sha256sum "$file" | cut -d' ' -f1)
  else
    actual=$(shasum -a 256 "$file" | cut -d' ' -f1)
  fi
  if [ "$actual" != "$expected" ]; then
    print_error "$(basename "$file") checksum mismatch: expected $expected, got $actual"
    return 1
  fi
}

# Prints the tag of the newest release of a GitHub owner/repo.
latest_release_tag() {
  curl -sI "https://github.com/$1/releases/latest" | grep -i location | sed 's/.*tag\///' | tr -d '[:space:]'
}

# install_from_tarball <url> <binary>: puts the tarball's <binary> in ~/.local/bin.
install_from_tarball() {
  local url="$1" binary="$2" work_dir
  work_dir=$(mktemp -d)
  curl -fLo "$work_dir/release.tar.gz" "$url"
  tar -xzf "$work_dir/release.tar.gz" -C "$work_dir"
  mkdir -p "$HOME/.local/bin"
  install -m 755 "$work_dir/$binary" "$HOME/.local/bin/$binary"
  rm -rf "$work_dir"
}
