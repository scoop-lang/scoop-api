# scoop-api

用 `scoop api` 离线查询 Scoop 声明、重载、导入路径和源码位置。可直接读已发布的站点，也可以按需生成项目或本地缓存中某个库的文档。

## 查询项目依赖

```sh
scoop api --project . search Json --cone scoop.json
scoop api --project . show parse --receiver Json
scoop api refresh --format json
```

`--project` 接受 Cone 目录或 `Cone.toml`，按当前目标的生产依赖图生成文档后查询。工作区须选中一个成员，多个成员时传入具体的成员目录。生成使用 `scoop doc --frozen`，首次生成后复用增量构建和文档缓存。PM 不联网，也不会改写项目的 `Cone.lock`。尚未锁定依赖时先运行 `scoop pm resolve`，缺少已锁定的包时用 `scoop pm fetch`。非默认目标要给这些命令传入相同的 `--target`。

`scoop api refresh [项目路径]` 只生成或更新站点，省略路径时由 PM 从当前目录查找项目。输出包含目标、Cone 数量和站点路径，JSON 中对应 `target`、`coneCount` 和 `docs`。站点保存在成员目录下的 `target/scoop-api/<目标>`。批量查询可用 `--docs` 指向返回的路径。刷新失败时命令报错，上次成功生成的站点仍可通过 `--docs` 查看。刷新不会更改默认查询位置。

## 在项目外查库

```sh
scoop api --package scoop:scoop.json:0.1.1 show parse --receiver Json
```

`--package` 接受已缓存库的完整坐标 `group:name:version`，只展示该库及其重导出的 API。它使用用户默认 registry，在 `$SCOOP_HOME/cache/scoop-api/`（默认 `~/.scoop/cache/scoop-api/`）下创建独立 Cone。首次用 `--offline` 解析精确版本并生成站点，后续用 `--frozen` 复用独立锁文件。缺少离线解析所需的索引、源码或传递依赖时会报错。独立解析的传递依赖版本可能和项目不同，核对项目实际使用的版本请用 `--project`。

`refresh`、`--project` 和 `--package` 会调用 Scoop 驱动，可能编译依赖并执行生成器。只对信任的项目和包使用这些模式。`--docs`、`--project` 和 `--package` 互斥。

## 命令约定

```sh
scoop api search "Option orElse" --limit 10 --offset 0
scoop api show assertEquals --cone scoop.test --format json
scoop api --docs target/docs show orElse --receiver Option
scoop api show Option --target aarch64-apple-darwin
```

查询选项可以放在子命令前后。默认读取安装根下的 `docs/<宿主默认目标>`，通常包含 `scoop.core` 和 `scoop.test`。显式的 `--docs` 指向包含 `api/index.json` 的具体站点，同时指定的目标须与站点一致。这两种模式只读文档，不启动驱动、编译器或 PM。

- `search` 按 Unicode 空白分词，所有词都要命中。精确名称优先，再按坐标、限定名和文档键排列。默认从第 0 项起返回 20 项。
- `show` 按名称、限定名、公开导入路径或文档键精确匹配，保留全部重载。两种查询均忽略名称的大小写。
- `--cone` 接受库名或完整坐标，包括重导出方。`--receiver` 匹配扩展接收者或成员所属类型。没有发布声明的公开绑定仍可查到。
- 查询成功时结果写入 stdout，退出 0。JSON 使用 schema 1，`status` 为 `ok` 或 `empty`，`total` 是分页前的数量。错误写入 stderr，JSON 使用 schema 2，包含诊断编号、说明、附注和退出码。生成、读取及格式错误退出 1，用法错误退出 2。

## 安装与试用

在不再随附同名命令的工具链上，运行 `scoop install scoop:scoop-api` 即可使用 `scoop api`。从本地检出安装可运行 `scoop install --path .`。Windows 使用 `sco install` 和 `sco api`。

已随附 `libexec/scoop/commands/scoop-api` 的工具链会拒绝安装同名子命令。过渡期间可直接构建和运行本仓库的可执行文件。以下命令为当前项目生成文档，再在依赖中查找 JSON 接口。

```sh
scoop build . --release -o target/bin/scoop-api
target/bin/scoop-api --project . show parse --receiver Json
```

直接运行时，显式 `--sysroot` 优先，其次由 `libexec/scoop/commands/` 的安装位置推导安装根，最后使用 `SCOOP_SYSROOT`。通过驱动运行时，将驱动选项放在 `api` 之前，例如 `scoop --sysroot /path/to/sdk api show Option`。生成时优先使用驱动传入的 `SCOOP_DRIVER`，否则从所选安装根的 `bin` 或 PATH 查找 `scoop`（Windows 为 `sco.exe`）。公开导入路径保留原始包名和反引号。文档列出的 API 仍需在项目中声明依赖并导入。

## 开发与验证

使用支持 `[build-dependencies]` 的 Scoop 工具链。构建时会自动准备 `scoop-codec-generator`，无需单独安装。命令行测试需要 Python 3.11 或更新版本。

```sh
scoop fmt . --check
scoop check . --release
scoop check . --tests --release
scoop test . --release
scoop build . --release -o target/bin/scoop-api
python3 scripts/check_cli.py --reader target/bin/scoop-api
scoop pm package . --check
```

Scoop 测试覆盖[查询](tests/query.scoop)、[参数与目标选择](tests/arguments.scoop)、[文档格式与读取错误](tests/site.scoop)。[命令行测试](https://github.com/scoop-lang/scoop-api/blob/main/scripts/check_cli.py) 使用临时工作区和隔离的本地 registry 验证增量刷新、失败恢复、包查询、驱动转发、标准流和退出码。[CI](https://github.com/scoop-lang/scoop-api/blob/main/.github/workflows/ci.yml) 在 Linux、macOS 和 Windows 上直接运行新构建的程序。

目标默认值、完整名称和别名来自编译器的 [targets.toml](https://github.com/scoop-lang/scoop/blob/main/compiler/target-data/targets.toml)。更新目标时运行以下命令，并提交变更后的 [data/targets.json](data/targets.json)。构建时嵌入这份数据，用户安装时无需编译器源码。

```sh
python3 scripts/update_targets.py ../scoop/compiler/target-data/targets.toml
```

## 发布到 Scoop Registry

[Release](https://github.com/scoop-lang/scoop-api/blob/main/.github/workflows/release.yml) 使用与 `scoop-example` 相同的工具链选择和 Registry 发布流程。首次发布的标签为 `scoop/scoop-api/v0.1.0`，后续版本的标签须与 `Cone.toml` 一致。

1. 在 Actions 中手动运行 Release，填写预期标签。流程会构建、测试、检查源码包，在模拟 S3 中验证发布和重试，并保存 `registry-candidate`。手动运行不会写入 R2。
2. 设置仓库变量 `R2_ENDPOINT_URL` 和 `R2_BUCKET_NAME`，以及 Actions secrets `R2_ACCESS_KEY_ID` 和 `R2_SECRET_ACCESS_KEY`。
3. 将对应版本标签推送到已验证的提交。仅标签推送触发 `publish` 作业。任一密钥为空或等于 `REPLACE_ME` 时，作业在上传前失败。补齐密钥后，在同一标签对应的 Release 运行中选择 **Re-run failed jobs**，复用已验证的候选包。

## 许可

沿用 Scoop 项目的 [MIT](LICENSE-MIT) 或 [Apache-2.0](LICENSE-APACHE) 双许可证。
