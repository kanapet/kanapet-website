# KANAPET Website 工作规则

- 开始修改前读 README.md、CONVENTIONS.md、docs/publishing.md，以及相关目录内更具体的规则。保留已有结构和约定。
- 本仓库公开。真实客户信息、内部报价、私有经营资料、数据库、凭证、原始设计不得入库；原始资料按本机全局 KANAPET 文件规则保存到仓库外。
- 正式产品图片使用 public/images/products/，单张不超过 500 KB，主图遵循 CONVENTIONS.md 的 82% 内容占比要求；按现有 SKU/命名方式保存。记录原始素材对应关系，不恢复 products_raw 源文件目录。
- 网站发布数据以 public/data/products.json 与 public/data/categories.json 为准。它们承接经过确认的产品资料，不替代仓库外业务产品主数据；两者有差异时先核对，不自动以一方覆盖另一方。
- public/js/data.js、页面产品事实和指纹由 tools/build_release.py 生成，不单独修改生成结果。content/confirmed-products.json 的已确认规格和图片记录，仅在用户明确确认变更后更新。
- 产品或发布相关修改按 docs/publishing.md 运行生成与验证流程；实际命令以项目当前文件为准。无需求不安装依赖或升级工具。
- main 推送会触发 Cloudflare 部署。未经用户明确授权，不 push、合并 PR、执行部署或回滚发布；不绕过发布保护。
- CONVENTIONS.md 中旧沙箱 TLS/hosts 说明是特定环境记录，不在此 Mac 自动修改系统 hosts 或 Git 全局 TLS 设置。
- 项目资料索引与文件管理遵循本机全局 KANAPET 规则；跨目录检查权限，删除、批量搬迁和敏感操作先列方案确认。结束时报告新增、修改、移动文件路径。
- 一次只执行一个明确范围的更新。未确认需求记录在 docs/UPDATE-QUEUE.md，不混入发布代码。开始前核对最新线上版本及 origin/main；预览使用 tools/preview_site.py。按 docs/publishing.md 捕获并核对线上 release、云端首图及全部改动路径；范围外变化先停止。预览确认与上线授权分别记录，未经当次明确上线授权不 push/部署。


## 五种语言、SEO 与 GEO 同一批更新

- 默认英文。每次从英文模板、产品发布数据与已确认事实开始，检查英文、简体中文、日语、西班牙语和意大利语。改动页面的正文、目录、筛选文案、搜索标题和描述、结构化数据、可见采购问答、语言链接、站点地图与 `llms.txt` 一起核对。复用照片、样式和联系入口，语言层不覆盖品牌色或 WhatsApp。
- 现有 100 个正式页面全部支持五语。新增页先在 `content/i18n/sync.json` 的 `expanded` 登记，每一页同步五语及对应 SEO、GEO，不保留仅中英文的例外。初期 82 页基线只用于追溯，不可改写。目录采购问答见 `catalog-guide.json`，原重点页问答见 `buyer-guide.json`。不要用英文占位，缺少产品事实时先核实。
- 先运行 `python3 tools/build_release.py`。在本地看五种语言和移动端，复核译文与事实。审阅、发布验证和生产构建均须通过 `python3 tools/build_release.py --check`。独立文案的核对方式见 `docs/publishing.md`。任何失败都要先修正，再重新预览。通过检查不等于授权发布。
