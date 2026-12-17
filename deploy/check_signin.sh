#!/bin/sh
# Check that nothing is served without signing in: run after every change to the setup.
#   ./check_signin.sh https://vizlish.example.uu.se
site=${1:?usage: ./check_signin.sh <site address>}
fail=0
for path in / /some-project /_stcore/health /_stcore/stream /_stcore/vizlish-files/any/scan.nii.gz; do
  code=$(curl -sk -o /dev/null -w '%{http_code}' "$site$path")
  case $code in
    401|403) echo "ok    $code $path" ;;
    *)       echo "OPEN  $code $path  <- served without sign-in"; fail=1 ;;
  esac
done
exit $fail
