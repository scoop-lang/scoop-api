"""Check the standalone command against a fresh multi-Cone documentation site."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def invoke(*args, code=0, env=None, cwd=None):
    result = subprocess.run(
        args, capture_output=True, check=False, env=env, cwd=cwd, timeout=90
    )
    assert result.returncode == code, (args, result)
    output, other = (
        (result.stderr, result.stdout) if code else (result.stdout, result.stderr)
    )
    assert not other, (args, result)
    return output.decode("utf-8")


def cone(root, name, source, dependencies=""):
    folder = root / name
    (folder / "src").mkdir(parents=True)
    (folder / "Cone.toml").write_text(
        f"""schema = 1
[cone]
group = "sample.{name}"
name = "{name}"
version = "0.1.0"
kind = "library"
description = "Local test fixture"
{dependencies}""",
        encoding="utf-8",
    )
    (folder / "src/api.scoop").write_text(
        f"package sample.{name}\n\n{source}\n", encoding="utf-8"
    )
    return folder


def toolchain_driver(driver):
    # The scoopup proxy needs the original home. Pin the paired driver before
    # moving the package test into a private home and local registry.
    path = Path(shutil.which(driver) or driver).absolute()
    proxy = path.with_name("scoopup.exe" if os.name == "nt" else "scoopup")
    if proxy.exists():
        for line in invoke(proxy, "show").splitlines():
            if line.startswith("Root: "):
                return Path(line.removeprefix("Root: ")) / "bin" / path.name
    return path


def check_packages(driver, reader, root):
    driver = toolchain_driver(driver)
    home = root / "isolated home"
    config = home / (
        "Library/Application Support" if sys.platform == "darwin" else "config"
    )
    (config / "scoop").mkdir(parents=True)
    (config / "scoop/config.toml").write_text(
        '[registry]\ndefault = "local"\n', encoding="utf-8"
    )
    commands = home / "commands"
    commands.mkdir()
    shutil.copy2(
        reader, commands / ("scoop-api.exe" if os.name == "nt" else "scoop-api")
    )
    env = {
        **os.environ,
        "SCOOP_HOME": str(home),
        "HOME": str(home),
        "APPDATA": str(config),
        "XDG_CONFIG_HOME": str(config),
        "SCOOP_PACKAGE_CACHE_DIR": str(home / "packages"),
    }
    library = cone(
        home, "base", "public fun value(): Int = 42\npublic fun other(): Int = 0"
    )
    facade = cone(
        home,
        "facade",
        "public import sample.base.value as number",
        '[dependencies]\n"sample.base:base" = "=0.1.0"\n',
    )
    for project in (library, facade):
        subprocess.run(
            [driver, "pm", "publish", "--offline", "--registry", "local", project],
            env=env,
            check=True,
            timeout=90,
        )

    # A broken, unrelated project must have no effect on a standalone lookup.
    unrelated = root / "unrelated"
    unrelated.mkdir()
    (unrelated / "Cone.toml").write_text("invalid", encoding="utf-8")

    def show(package, name, code=0):
        return json.loads(
            invoke(
                driver,
                "api",
                "show",
                name,
                "--package",
                package,
                "--format=json",
                cwd=unrelated,
                env=env,
                code=code,
            )
        )

    coordinate = "sample.facade:facade:0.1.0"
    result = show(coordinate, "number")
    (item,) = result["items"]
    assert item["coordinate"] == "sample.base:base:0.1.0"
    assert any(binding["coordinate"] == coordinate for binding in item["imports"])
    (lock,) = (home / "cache/scoop-api").glob("*/Cone.lock")
    first = lock.read_bytes()
    assert show(coordinate, "other")["status"] == "empty"
    assert show(coordinate, "number") == result
    assert lock.read_bytes() == first
    assert show("sample.facade:facade:9.0.0", "number", code=1)["code"] == "E2202"
    assert [p.name for p in unrelated.iterdir()] == ["Cone.toml"]


def check_project(driver, reader, root, provider, consumer, target):
    env = {**os.environ, "SCOOP_DRIVER": str(shutil.which(driver) or driver)}

    def run(*args, code=0, cwd=root):
        return json.loads(
            invoke(reader, "--format=json", *args, code=code, env=env, cwd=cwd)
        )

    lock = consumer / "Cone.lock"
    original = lock.read_bytes()
    site = consumer / "target/scoop-api" / target
    result = run("show", "showReading", "--project", consumer / "Cone.toml")
    assert result["items"][0]["coordinate"] == "sample.provider:provider:0.1.0"
    index = site / "api/index.json"
    modified = index.stat().st_mtime_ns
    refreshed = run("refresh", cwd=consumer / "src")
    assert Path(refreshed.pop("docs")).samefile(site)
    assert refreshed == {
        "schema": 1,
        "kind": "refresh",
        "status": "ok",
        "target": target,
        "coneCount": 2,
    }
    assert index.stat().st_mtime_ns == modified
    assert run("--docs", site, "show", "showReading") == result
    assert lock.read_bytes() == original

    source = provider / "src/api.scoop"
    previous = source.read_text(encoding="utf-8")
    source.write_text("invalid Scoop\n", encoding="utf-8")
    failure = run("refresh", consumer, code=1)
    assert (failure["schema"], failure["code"]) == (2, "E2202")
    assert "scoop doc" in failure["message"]
    assert run("--docs", site, "show", "showReading") == result
    source.write_text(previous, encoding="utf-8")
    assert lock.read_bytes() == original

    missing = cone(root, "unlocked", "public fun absent(): Int = 1")
    error = run("--project", missing, "search", "absent", code=1)
    assert "scoop pm resolve" in error["notes"][0]["message"]
    assert not (missing / "Cone.lock").exists()

    # The two read-only modes still work with an unusable driver.
    disabled = {**env, "SCOOP_DRIVER": str(root / "nonexistent")}
    args = ["show", "showReading", "--format=json"]
    assert json.loads(invoke(reader, "--docs", site, *args, env=disabled)) == result
    assert (
        json.loads(
            invoke(reader, "--sysroot", root / "selected sdk", *args, env=disabled)
        )
        == result
    )
    assert not (root / "target").exists()

    workspace = root / "workspace"
    for name in ("one", "two"):
        cone(workspace, name, "public fun answer(): Int = 42")
    (workspace / "Cone.toml").write_text(
        'schema = 1\n[workspace]\nmembers = ["one", "two"]\n', encoding="utf-8"
    )
    assert "member" in run("refresh", workspace, code=2)["message"]
    subprocess.run(
        [driver, "pm", "resolve", workspace, "--workspace", "--offline"],
        check=True,
        capture_output=True,
        timeout=90,
    )
    for name in ("one", "two"):
        member = workspace / name
        result = run("--project", member, "show", "answer")
        assert result["items"][0]["coordinate"] == f"sample.{name}:{name}:0.1.0"
        assert (member / "target/scoop-api" / target / "api/index.json").is_file()


def check(driver, reader, root):
    provider = cone(
        root,
        "provider",
        """/**
 * Formats a reading. Unicode: α中.
 */
@DocAlias("reading text")
public fun describe(value: Int = 5): String = f"reading=${value}"
public fun choose(value: Int): Int = value
public fun choose(value: String): String = value
private fun hidden(): Int = 0""",
    )
    consumer = cone(
        root,
        "consumer",
        """public import sample.provider.describe as showReading
public import sample.provider.describe as `show reading`""",
        '[dependencies]\n"sample.provider:provider" = { version = "0.1.0", path = "../provider" }\n',
    )
    site = root / "published site"

    def document():
        subprocess.run(
            [
                driver,
                "doc",
                consumer,
                "--offline",
                "--output-dir",
                site,
            ],
            check=True,
            timeout=180,
        )

    def query(*arguments, code=0):
        return json.loads(
            invoke(reader, "--docs", site, "--format=json", *arguments, code=code)
        )

    document()
    index = json.loads((site / "api/index.json").read_bytes())
    target = index["target"]
    help_text = invoke(reader, "--help")
    assert "search" in help_text and "show" in help_text
    result = query("show", "sample.consumer.showReading", "--cone=consumer")
    assert (result["schema"], result["target"], result["total"]) == (1, target, 1)
    (item,) = result["items"]
    assert item["coordinate"] == "sample.provider:provider:0.1.0"
    assert any(
        row["reexport"] and row["path"] == "`sample`.`consumer`.`show reading`"
        for row in item["imports"]
    )
    assert query("show", "show reading") == result
    source = item["declaration"]["source"]
    assert source["line"] > 1 and source["byteEnd"] > source["byteStart"]
    assert (site / source["url"].split("#")[0]).is_file()
    assert query("search", "α中 reading text")["total"] == 1
    assert query("show", "hidden")["status"] == "empty"
    assert query("show", "choose")["total"] == 2
    page = query("search", "choose", "--limit=1", "--offset", "1")
    assert (page["total"], len(page["items"]), page["offset"]) == (2, 1, 1)
    text = invoke(reader, "show", "describe", "--docs", site)
    assert "α中" in text and " (re-export)" in text

    # Use a separate installation to exercise driver dispatch even when the
    # development toolchain provides an older command under the same name.
    sdk = root / "selected sdk"
    commands = sdk / "libexec/scoop/commands"
    commands.mkdir(parents=True)
    installed = commands / ("scoop-api.exe" if os.name == "nt" else "scoop-api")
    shutil.copy2(reader, installed)
    shutil.copytree(site / "api", sdk / "docs" / target / "api")
    args = ["show", "describe"]
    assert invoke(driver, "--sysroot", sdk, "api", *args) == text
    assert invoke(reader, *args, "--sysroot", sdk) == text
    assert invoke(reader, *args, env={**os.environ, "SCOOP_SYSROOT": str(sdk)}) == text
    assert (
        invoke(installed, *args, env={**os.environ, "SCOOP_SYSROOT": str(root)}) == text
    )

    other = (
        "x86_64-unknown-linux-gnu"
        if target != "x86_64-unknown-linux-gnu"
        else "aarch64-apple-darwin"
    )
    for arguments, code, diagnostic in [
        (["show", "choose", "--target", other], 1, "E1801"),
        (["search", "choose", "--limit", "0"], 2, "E2503"),
        (["show", "--bad"], 2, "E2001"),
        (["show", "choose", "--target", "unknown"], 2, "E2301"),
    ]:
        error = query(*arguments, code=code)
        assert (error["schema"], error["kind"], error["exitCode"], error["code"]) == (
            2,
            "error",
            code,
            diagnostic,
        )
    error = json.loads(
        invoke(reader, "--docs", root, "show", "x", "--format", "json", code=1)
    )
    assert error["code"] == "E2201" and error["notes"][0]["code"] == "H1801"
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    with os.fdopen(write_fd, "wb") as pipe:
        result = subprocess.run(
            [reader, "--bad"],
            stderr=pipe,
            stdout=subprocess.PIPE,
            check=False,
            timeout=30,
        )
        assert result.returncode == 2 and not result.stdout
        result = subprocess.run(
            [reader, "--docs", site, "show", "choose"],
            stdout=pipe,
            stderr=subprocess.PIPE,
            check=False,
            timeout=30,
        )
        assert result.returncode == 0 and not result.stderr, result

    check_project(driver, reader, root, provider, consumer, target)
    for folder in (consumer, provider):
        path = folder / "src/api.scoop"
        path.write_text(
            path.read_text(encoding="utf-8").replace("describe", "formatReading"),
            encoding="utf-8",
        )
    document()
    assert query("show", "describe")["status"] == "empty"
    assert (
        "formatReading"
        in query("show", "showReading")["items"][0]["declaration"]["signature"]
    )
    updated = json.loads(
        invoke(
            reader,
            "--project",
            consumer,
            "show",
            "showReading",
            "--format=json",
            env={**os.environ, "SCOOP_DRIVER": str(shutil.which(driver) or driver)},
        )
    )
    assert "formatReading" in updated["items"][0]["declaration"]["signature"]
    check_packages(driver, reader, root)
    print("Published, project and package queries passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--driver", default="sco" if os.name == "nt" else "scoop")
    parser.add_argument("--reader", required=True, type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve() / "API test"
        root.mkdir()
        check(args.driver, args.reader.resolve(), root)


if __name__ == "__main__":
    main()
