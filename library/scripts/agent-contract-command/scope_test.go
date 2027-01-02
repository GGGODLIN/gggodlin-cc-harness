package main

import (
  "reflect"
  "testing"
)

func TestScopePlaces(t *testing.T) {
  home := t.TempDir()
  t.Setenv("HOME", home)
  for _, tc := range []struct{
    text string
    want []string
  }{
    {`R=~/one; git -C "$R" -C two commit`, []string{home+"/one", "two"}},
    {`cd first; pushd ../second; git -C "third repo" commit`, []string{"first", "../second", "third repo"}},
    {`"$tool" check | grep commit`, []string{}},
    {`bash "$s" url # commit`, []string{}},
    {`bash "$s" /compare/commit/b2`, []string{}},
    {`R="$HOME/one"; cd "$R" || exit; git commit`, []string{home+"/one"}},
    {`env -u UNSET "$tool" check | grep commit`, []string{}},
    {`git -c color.ui=false -C ~/one commit; git -C ~/two commit`, []string{home+"/one", home+"/two"}},
    {`env -i HOME="$d" node --test x; git log --format=%scommit`, []string{}},
    {`D=.scratch/report; git commit --only -m x -- $D/a.md ${D}/b.md`, []string{}},
    {`cd x || exit; git commit -m x`, []string{"x"}},
    {`bash -c 'cd /tmp && git -C /other commit'`, []string{"/tmp", "/other"}},
    {`f() { git -C /a commit; }; (cd /b); echo "$(git -C /c status)"`, []string{"/a", "/b", "/c"}},
    {`git -C /a status && git -C /b push; git log --format=%scommit`, []string{"/a", "/b"}},
    {`R=/a; D="$R/b"; git -C"$D" -c key=value commit`, []string{"/a/b"}},
    {`R=/a; env GIT_WORK_TREE="$R" git --git-dir="$R/.git" commit`, []string{"/a", "/a/.git"}},
    {`git -C ./a --work-tree ../b --git-dir=../b/.git commit`, []string{"./a", "../b", "../b/.git"}},
    {`git checkout -b fix/docs main; git commit -C HEAD`, []string{}},
    {`git -C /b log --format=%s; git stash list; git commit`, []string{"/b"}},
    {`git -C ./one -C /two -c user.name=t commit`, []string{"./one", "/two"}},
    {`git checkout feature; git commit; git apply p`, []string{}},
    {`cp f .; echo x > "$file"; git commit -- "$D/a"`, []string{}},
    {`git add --renormalize .; git -c include.path=/tmp/file -C /a commit`, []string{"/a"}},
    {`git log --grep commit; git stash pop; grep commit log`, []string{}},
    {`"$prog" --help | grep commit`, []string{}},
    {`git --git-dir=/a/.git --work-tree /a commit`, []string{"/a/.git", "/a"}},
    {`GIT_DIR=/a/.git GIT_WORK_TREE=/a git commit`, []string{"/a/.git", "/a"}},
    {`cd new && git init -q && git add . && git commit -qm base`, []string{"new"}},
  } {
    got, ok := scopePlan(tc.text)
    if !ok || !reflect.DeepEqual(got.Places, tc.want) {
      t.Errorf("%s: got %v, %t; want %v", tc.text, got, ok, tc.want)
    }
  }
}

func TestUnprovenScope(t *testing.T) {
  for _, text := range []string{
    `git "--git-dir=$x" commit`, `git "--work-tree=$x" commit`, `git "-C$x" commit`,
    `env "GIT_WORK_TREE=$x" git commit`, `bash -c -- 'cd "$missing"; git commit'`,
    `cd -; git commit`, `cd $(pwd); git commit`, `cd "$x"; git commit`,
    `R=/a; R=/b; git -C "$R" commit`, `if ok; then R=/a; fi; git -C "$R" commit`,
    `R=/a; for R in /b; do git -C "$R" commit; done`,
    `printf x | xargs -I{} git -C {} commit`, `git -C "$R" commit`,
    `bash -c "$cmd" # commit`, `bash -c 'cd "$1"; git commit' sh x`,
    `git -C /a commit; echo "$(cd "$x"; git status)"`,
    `git -C /a commit; cat <(git -C "$x" status)`,
    `git --git-dir="$x" commit`, `GIT_WORK_TREE="$x" git commit`,
    `"$G" -C /config commit -m x`, `G=git; "$G" commit`, `alias save=git; save commit`,
    `bash "$option" -c 'git -C "$x" commit'`, `env -u HOME bash -c 'git -C ~/x commit'`,
    `git -C "$HOME" commit; cd "$(pwd)"`, `git -C "${R:-/tmp}" commit`,
    `git checkout HEAD -- .; git commit`, `git apply p; git commit`,
    `git stash pop; git commit`, `git stash apply; git commit`, `git restore .; git commit`,
    `git -c k=v am p; git commit`, `git -C /a cherry-pick ref; git commit`,
  } {
    if steps, ok := scopePlan(text); ok { t.Errorf("%s: unexpected proof %v", text, steps) }
  }
}
