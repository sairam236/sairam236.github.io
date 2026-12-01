# SideVoice Repo

SideVoice 的官方 Sileo / Cydia 插件源。

**源地址：<https://sidevoicerepo.github.io/>**

作者 **Quasar** · 联系 <sidevoice@126.com>

在 Sileo 里打开「源」→ 右上角 `+` → 粘贴地址 → 添加。
或者直接点：[添加到 Sileo](sileo://source/https://sidevoicerepo.github.io/)

---

## 现在源里有什么

**源能正常访问，暂时是空的。**

`debs/` 目录还是空的，等 SideVoice 的 deb 放进去，索引会自动更新。

介绍页 `depictions/com.sidevoice.tweak.json` 和精选横幅 `featured/sidevoice.png` 已经写好，插件 deb 一进 `debs/`，Sileo 里就会自动出现完整的介绍页和首页横幅——不需要改任何代码。

---

## 目录结构

```
.
├── config.json          # 源元信息与精选横幅配置
├── index.html           # 落地页模板，插件列表由构建脚本注入
├── CydiaIcon.png        # 源图标，512×512
├── depictions/          # 包的介绍页（SileoDepiction）
├── featured/            # 精选横幅，1920×1080
├── debs/                # 待发布的 .deb 放这里
├── tools/
│   ├── build_repo.py    # 构建索引与签名
│   └── check.py         # 发布前自检
├── .github/workflows/
│   └── deploy.yml       # push 到 main 自动构建并发布
└── _site/               # 构建产物，GitHub Pages 托管
```

---

## 发布一个新版本

```bash
# 1. 把 deb 放进 debs/
cp SideVoice_1.0.0_iphoneos-arm64.deb debs/

# 2. 构建
python3 tools/build_repo.py --clean --base-url https://sidevoicerepo.github.io

# 3. 自检
python3 tools/check.py _site

# 4. 推送，GitHub Actions 会自动部署
git add -A && git commit -m "SideVoice 1.0.0" && git push
```

`--base-url` 必须是正式域名。索引里存的是绝对地址，写错会导致手机上图标空白、介绍页打不开。

---

## 更新插件

包靠 `Package:` 字段识别，不靠文件名；版本靠 `Version:` 判断。

更新就是**改版本号、重新打包、删掉旧包**：

```bash
# control 里 Version: 1.0.0 → 1.1.0
dpkg-deb --root-owner-group -Zxz --build SideVoice \
  debs/com.sidevoice.tweak_1.1.0_iphoneos-arm64.deb

rm debs/com.sidevoice.tweak_1.0.0_iphoneos-arm64.deb   # 删旧包

python3 tools/build_repo.py --clean --base-url https://sidevoicerepo.github.io
python3 tools/check.py _site
git add -A && git commit -m "SideVoice 1.1.0" && git push
```

Sileo 刷新后会出现「更新」按钮。升级会覆盖旧文件，`/var/mobile` 里的用户数据不会被清掉。

**注意**：只换文件名、不改 `Version`，客户端会认为没有变化，不会提示更新。包名 `com.sidevoice.tweak` 也不能改——改了等于发了个新插件，老用户不会升级。

---

## 签名

源已用 GPG 签名，私钥存在仓库的 `GPG_PRIVATE_KEY` secret 里，构建时自动导入。客户端不会提示「未验证的源」。

用的是同一把长期密钥。换密钥等于换了源的身份证，已加源的用户会校验失败，需要删掉源重加。

---

## 常见问题

**加了源，什么都没有？**
`debs/` 是空的。放个 deb 进去推送即可。

**图标空白 / 介绍页打不开？**
`--base-url` 跟实际部署地址不一致，改完重新构建。

**改了 depiction，手机上没变化？**
Sileo 有缓存，删掉源重加或等几分钟。

---

## 参考

- [Sileo 开发者文档](https://developer.getsileo.app/) —— 仓库规范、SileoDepiction 全部字段
- [Debian Repository Format](https://wiki.debian.org/DebianRepository/Format) —— `Release` / `Packages` 权威定义