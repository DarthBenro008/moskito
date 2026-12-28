#!/bin/sh
# Adds every package to a plain Blood app with Blood's package manager, from the last commit here,
# and checks that each compiles with only the access the README tells people to grant.
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
export BLOOD_PKG_ALLOW_LOCAL=1 BLOOD_PKG_CACHE="$dir/cache"
http=Clock,Fs,Net,Process,Random,Scheduler
mkdir "$dir/api"; cd "$dir/api"
cat > package.blood <<'EOF'
Package {
    name: "api"
    entry: "api.main"
    grants: [
        Grant { via: ["http", "schedule"], caps: [.Clock] }
        Grant { via: ["http", "tls"], caps: [.Fs] }
        Grant { via: ["http", "tls.io"], caps: [.Fs, .Net] }
    ]
}
EOF
cat > main.blood <<'EOF'
namespace api

@derive(http.Api)
service Hello { @http.get(path: "/") fn hello() -> str }
layer Hello.Live: Hello { fn hello() -> str { "hi" } }

pub fn main() fails { std.sys.IoError, http.RouteConflict } {
    provide {
        std.sys.Host, std.tasks.PoolTasks, moskito.web.Log.Stderr, moskito.web.Ids,
        Hello.Live, Hello.Http.App, moskito.StrictParams(Hello.Http.contract()), moskito.web.Stack(.{})
    } { moskito.serve(8080, Hello.Http.contract(), .{})? }
}
EOF
blood pkg add http --caps $http >/dev/null
blood pkg add sql --caps Clock >/dev/null
rev=$(git -C "$root" rev-parse HEAD)
add() { blood pkg add "file://$root" --rev "$rev" --path "packages/$1" --name "$2" --caps "$3" >/dev/null; }
add moskito moskito $http
add web moskito.web $http,Stdio
add db moskito.db Clock,Stdio
add work moskito.work Process,Scheduler
add net moskito.net Clock,Net,Process,Scheduler
blood check
echo "package smoke passed"
