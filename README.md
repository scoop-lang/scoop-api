# scoop-api

`scoop api` 在本机查询 `scoop doc` 发布的声明。查询只读站点中的 `api/index.json` 和它列出的 Cone 数据，离线运行。程序不调用编译器、语言服务器或包管理器。

## 命令约定

```sh
scoop api search "Option orElse" --limit 10 --offset 0
scoop api show assertEquals --cone scoop.test --format json
scoop api --docs target/docs show orElse --receiver Option
scoop api search Process --target aarch64-apple-darwin
```

全局参数 `--sysroot`、`--docs`、`--target`、`--cone`、`--receiver` 和 `--format text|json` 可放在子命令前后。默认查找安装根下的 `docs/<宿主默认目标>`。显式的 `--docs` 指向具体站点，同时指定的目标须与站点一致。

- `search` 按 Unicode 空白分词，所有词都要命中。精确名称优先，再按坐标、限定名和文档键排列。默认从第 0 项起返回 20 项。
- `show` 按名称、限定名、公开导入路径或文档键精确匹配，保留全部重载。两种查询均忽略名称的大小写。
- `--cone` 接受库名或完整坐标，包括重导出方。`--receiver` 匹配扩展接收者或成员所属类型。没有发布声明的公开绑定仍可查到。
- 成功时结果写入 stdout，退出 0。JSON 使用 schema 1，`status` 为 `ok` 或 `empty`，`total` 是分页前的数量。错误写入 stderr，JSON 使用 schema 2，包含诊断编号、说明、附注和退出码。读取及格式错误退出 1，用法错误退出 2。

## 安装与试用

在不再随附同名命令的工具链上，发布后运行 `scoop install scoop:scoop-api` 即可使用 `scoop api`。从本地检出安装可运行 `scoop install --path .`。Windows 使用 `sco install` 和 `sco api`。

已随附 `libexec/scoop/commands/scoop-api` 的工具链会拒绝安装同名子命令。过渡期间可直接构建和运行本仓库的可执行文件。以下命令为当前项目生成文档，再在依赖中查找 JSON 接口。

```sh
scoop build . --release -o target/scoop-api
scoop doc . --output-dir target/docs
target/scoop-api --docs target/docs show parse --receiver Json
```

直接运行时，显式 `--sysroot` 优先，其次由 `libexec/scoop/commands/` 的安装位置推导安装根，最后使用 `SCOOP_SYSROOT`。通过驱动运行时，将驱动选项放在 `api` 之前，例如 `scoop --sysroot /path/to/sdk api show Option`。无需选择安装根时可直接指定 `--docs`。公开导入路径保留原始包名和反引号。文档列出的 API 仍需在项目中声明依赖并导入。

## 开发与验证

使用含 `scoop.codec` 生成器的 Scoop 工具链。如果工具链未随附生成器，先运行 `scoop install scoop:scoop-codec-generator`。本地验证使用 Python 3.11 或更新版本。

```sh
scoop fmt . --check
scoop check . --release
scoop check . --tests --release
scoop test . --release
scoop build . --release -o target/scoop-api
python3 scripts/check_cli.py --reader target/scoop-api
scoop pm package . --check
```

[Scoop 测试](tests)覆盖查询、参数、目标、数据格式和错误路径。[命令行测试](scripts/check_cli.py)用两份临时 Cone 生成真实文档，验证查询、改名后的更新、驱动转发、标准流和退出码。[CI](.github/workflows/ci.yml) 在 Linux、macOS 和 Windows 上直接运行新构建的程序。

目标默认值、完整名称和别名来自编译器的 [targets.toml](https://github.com/scoop-lang/scoop/blob/main/compiler/target-data/targets.toml)。更新目标时运行以下命令，并提交变更后的 [data/targets.json](data/targets.json)。构建时嵌入这份数据，用户安装时无需编译器源码。

```sh
python3 scripts/update_targets.py ../scoop/compiler/target-data/targets.toml
```

## 发布到 Scoop Registry

[Release](.github/workflows/release.yml) 使用与 `scoop-example` 相同的工具链选择和 Registry 发布流程。首次发布的标签为 `scoop/scoop-api/v0.1.0`，后续版本的标签须与 `Cone.toml` 一致。

1. 在 Actions 中手动运行 Release，填写预期标签。流程会构建、测试、检查源码包，在模拟 S3 中验证发布和重试，并保存 `registry-candidate`。手动运行不会写入 R2。
2. 设置仓库变量 `R2_ENDPOINT_URL` 和 `R2_BUCKET_NAME`，以及 Actions secrets `R2_ACCESS_KEY_ID` 和 `R2_SECRET_ACCESS_KEY`。
3. 将对应版本标签推送到已验证的提交。仅标签推送触发 `publish` 作业。任一密钥为空或等于 `REPLACE_ME` 时，作业在上传前失败。补齐密钥后，在同一标签对应的 Release 运行中选择 **Re-run failed jobs**，复用已验证的候选包。

## 许可

沿用 Scoop 项目的 [MIT](LICENSE-MIT) 或 [Apache-2.0](LICENSE-APACHE) 双许可证。
