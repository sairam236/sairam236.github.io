# SideVoice Repo

SideVoice 的官方 Sileo / Cydia 插件源。

**源地址：<https://sidevoicerepo.github.io/>**

作者 **Quasar** · 联系 <sidevoice@126.com>

在 Sileo 里打开「源」→ 右上角 `+` → 粘贴上面的地址 → 添加。
或者直接点：[添加到 Sileo](sileo://source/https://sidevoicerepo.github.io/)

---

## 这是什么

SideVoice 是一款专为 **iOS 15–16 越狱设备**打造的系统级虚拟麦克风与屏幕回放插件（支持 Rootless / Rootful）。

- **虚拟麦克风**：把人声与音乐混音、或纯音频替换，实时切换
- **Sidechain Ducking**：说话时自动压低背景音乐
- **抗回声消除**：微信、QQ、FaceTime、Discord 等应用里不炸麦
- **屏幕回放**：低内存占用的后台环形缓存，全局悬浮球一键毫秒级回看前屏幕，可直接存进相册

本仓库既是这个插件的发布源，也顺手把「怎么做一个能用的 Sileo 源」这件事落成了几个脚本。

---

## 现在源里有什么

| 包 | 版本 | 架构 | 说明 |
|---|---|---|---|
| `com.sidevoice.repo.welcome` | 1.0.0 | `iphoneos-arm` | 源连通性验证包。装上会在设备里留一个说明文件，不碰任何系统文件，可以随时卸载 |

`depictions/com.sidevoice.tweak.json` 里已经写好了 SideVoice 的完整介绍页，等真正的插件 deb 放进 `debs/` 之后，索引会**自动**把它挂上，精选横幅也会自动出现——不需要改任何代码。

---

## 目录结构

```
.
├── config.json          # 源的元信息（Origin / Label / 架构）与精选横幅配置
├── index.html           # 落地页模板，插件列表由构建脚本注入
├── CydiaIcon.png        # 源图标，512×512
├── depictions/          # 每个包的介绍页（SileoDepiction JSON）
├── featured/            # 精选横幅图，1920×1080
├── debs/                # 所有待发布的 .deb 放这里
├── tools/
│   ├── build_repo.py    # 构建：debs/ + depictions/ → Packages / Release / 签名
│   └── check.py         # 自检：发布前确认源真的能用
├── .github/workflows/
│   └── deploy.yml       # push 到 main 自动构建并发布到 GitHub Pages
└── _site/               # 构建产物（由 GitHub Pages 直接托管）
```

---

## 发布一个新版本

```bash
# 1. 把新的 deb 放进 debs/
cp SideVoice_1.1.0_iphoneos-arm64.deb debs/

# 2. 构建（本地预览用 localhost，正式发布用正式域名）
python3 tools/build_repo.py --clean --base-url https://sidevoicerepo.github.io

# 3. 自检 —— 这一步会告诉你源到底能不能被客户端正常读取
python3 tools/check.py _site

# 4. 推上去，GitHub Actions 会自动重新构建并部署
git add -A && git commit -m "SideVoice 1.1.0" && git push
```

**`--base-url` 一定要写正式域名。** 索引里的 `SileoDepiction`、`Icon`、精选横幅全是绝对地址，写成 `localhost` 部署上去之后，手机上的源会没有图标、介绍页也打不开。

---

## 更新一个插件（版本怎么管）

这是最容易搞错的地方，先记住一句话：

> **包靠 `Package:` 字段识别，不靠文件名。版本靠 `Version:` 字段判断新旧。**

所以更新插件**只需要两步**：改 `DEBIAN/control` 里的 `Version`，然后重新打包。文件名随便叫什么都行——`SideVoice.deb`、`com.sidevoice.tweak_9.9.deb` 都不影响客户端识别。

### 推荐做法：换版本号 + 删掉旧包

```bash
# 1. 改 control
#    Version: 1.0.0  →  Version: 1.1.0

# 2. 重新打包（文件名带上版本号，纯粹为了自己看得清）
dpkg-deb --root-owner-group -Zxz --build SideVoice \
  debs/com.sidevoice.tweak_1.1.0_iphoneos-arm64.deb

# 3. 删掉旧的那份，只留最新
rm debs/com.sidevoice.tweak_1.0.0_iphoneos-arm64.deb

# 4. 重建 + 自检 + 推送
python3 tools/build_repo.py --clean --base-url https://sidevoicerepo.github.io
python3 tools/check.py _site
git add -A && git commit -m "SideVoice 1.1.0" && git push
```

手机上 Sileo 刷新后会出现「更新」按钮，点一下就是升级。升级走的是 dpkg 的正常流程，会覆盖旧文件，你在 `/var/mobile` 里的用户数据不会被清掉。

### 三种做法，只有一种是对的

| 做法 | 结果 |
|---|---|
| **改版本号 + 删旧包** ✅ | 客户端显示更新，用户能平滑升级 |
| 改版本号 + 保留旧包 ⚠️ | 两个版本并存，客户端装最新那个。旧包一直占仓库空间，用户看不到历史版本（Sileo 不展示多版本），不推荐但不出错 |
| **只换文件名、版本号不变** ❌ | 客户端认为「还是同一个版本」，**不会提示更新**。即使 deb 内容完全不同 |

最后一种是最容易踩的坑——你确实换了文件，但 `Version: 1.0.0` 没变，Sileo 就认为没变化。

### 关于文件名重复

同一个文件名（比如 `com.sidevoice.tweak_1.1.0_iphoneos-arm64.deb`）连续用两次是**完全可以**的：后一次打包直接覆盖前一个文件，`git` 里也能看到替换后的内容。只要版本号递增了，客户端就会正常收到更新。

反过来，**同版本号不同文件名**放两份进 `debs/` 会出问题：索引里出现两条 `Package: com.sidevoice.tweak` + `Version: 1.0.0`，客户端只会随便挑一条。`check.py` 能跑过（两条都自洽），但这种状态没有任何意义，别这么做。

### 包名不能改

`Package: com.sidevoice.tweak` 就是安装到设备上的唯一标识。改了包名等于发布了一个全新插件，已装用户不会升级，只会多出一个并存的包。真要换包名，得在旧的 `control` 里加一行 `Replaces: 新包名`。

---

## 两个脚本在干什么

### `tools/build_repo.py`

做四件事，顺序不能乱：

1. **收包**——扫 `debs/*.deb`，用 `apt-ftparchive` 读控制信息生成 `Packages`
2. **补字段**——按包名找到 `depictions/<bundleid>.json` 和图标，把 `SileoDepiction`、`Icon` 写进索引
3. **出索引**——`Packages` + `.gz` / `.bz2` / `.xz`（gzip 的 mtime 归零，保证同样的输入每次产出字节一致）
4. **算校验和**——`Release` 里写 `MD5Sum` / `SHA1` / `SHA256` / `SHA512` 四段

有个坑值得单独说：`Release` 的校验和列表里**不能包含 `Release` 自己**。`apt-ftparchive release .` 会把它自己也算进去，客户端校验必然失败——这也是原来那版 workflow 跑不通的原因之一。

有 GPG 私钥时会顺带签 `Release.gpg` 和 `InRelease`，并把公钥导出成 `repo.gpg` / `repo.asc` 一起发布。

### `tools/check.py`

发布前跑一次，比装到手机上再发现问题省事得多。检查：

- 必备文件齐不齐（`Packages` / `Release`），`Packages` 是不是空的
- 每个包的必需字段、`Filename` 是不是相对路径、文件在不在、`Size` 和 `SHA256` 对不对得上
- 三个压缩索引解压后跟 `Packages` 是否一致
- `Release` 八个必填字段、四段哈希逐条核对、**有没有自引用**
- 签名能不能用发布的公钥验过
- 精选横幅和介绍页指向的图片是否真实存在、包的 `class` 字段是否符合 Sileo 规范

返回非零退出码就说明有阻塞问题，CI 里会直接拦下来。

---

## 在 GitHub 上开启自动发布

1. 仓库 **Settings → Pages → Source** 选 **GitHub Actions**
2. （可选）**Settings → Secrets and variables → Actions** 加 `GPG_PRIVATE_KEY`，值是导出的私钥：

   ```bash
   FPR=$(gpg --list-secret-keys --with-colons | awk -F: '/^fpr/{print $10; exit}')
   gpg --armor --export-secret-keys "$FPR"
   ```

3. （可选）如果私钥设了密码，再加一个 `GPG_PASSPHRASE`

配置了私钥之后，构建会自动签名，客户端就不会再提示「未验证的源」。**不配也能用**，只是 Sileo 里这个源会带一个黄色警告。

> 签名用的是同一把长期密钥。换密钥等于换了源的身份证，已经加过源的用户会收到校验失败，需要删掉源重加。第一次正式发布前就把密钥定下来。

---

## 本地预览

```bash
python3 -m http.server 8080 --directory _site
```

然后浏览器打开 <http://localhost:8080>。想验证客户端能不能真的读到，可以把源地址临时指向 `http://<你电脑的局域网 IP>:8080` 在手机上试——但这只适合调试，正式源必须是 HTTPS。

---

## 常见问题

**加了源，Sileo 里什么都没有？**
先看 `check.py` 的输出。最常见的是 `debs/` 是空的（`Packages` 0 字节），或者 `--base-url` 跟实际部署地址不一致。

**图标是空白 / 介绍页打不开？**
`--base-url` 写错了。索引里存的是绝对地址，改完必须重新构建，只改 `config.json` 不够。

**客户端提示「未验证的源」？**
没签名。配 `GPG_PRIVATE_KEY` 后重新构建即可。

**改了 depiction，手机上没变化？**
Sileo 有缓存。删掉源重新添加，或者等几分钟。

**`Filename` 为什么要用相对路径？**
APT 会拿 `Release` 所在地址去拼 `Filename`。写成绝对路径在换域名或加 CDN 之后会全线失效。

---

## 参考

- [Sileo 开发者文档](https://developer.getsileo.app/) —— 仓库规范、SileoDepiction 全部字段
- [Debian Repository Format](https://wiki.debian.org/DebianRepository/Format) —— `Release` / `Packages` 的权威定义
- [repo.dynastic.co](https://repo.dynastic.co/) / [repo.chariz.com](https://repo.chariz.com/) —— 可以拿来对照的真实源

---

## 联系

有问题、发现 bug，或者想装 SideVoice，发邮件到 [sidevoice@126.com](mailto:sidevoice@126.com)。

作者：**Quasar**