"""Check the standalone command against a fresh multi-Cone documentation site."""

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def invoke(*args, code=0, env=None):
    result = subprocess.run(args, capture_output=True, check=False, env=env, timeout=90)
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
{dependencies}""",
        encoding="utf-8",
    )
    (folder / "src/api.scoop").write_text(
        f"package sample.{name}\n\n{source}\n", encoding="utf-8"
    )
    return folder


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
    print("Published site and command dispatch passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--driver", default="sco" if os.name == "nt" else "scoop")
    parser.add_argument("--reader", required=True, type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        check(args.driver, args.reader.resolve(), Path(directory).resolve())


if __name__ == "__main__":
    main()
