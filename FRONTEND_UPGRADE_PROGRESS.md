
### 3.0 首页与工作台
- Home、TopBar、HomeWorkspace 复用导航搜索，收拢会员明细，压缩工作台首屏，保留独立品牌入口和 Glacier Flow。
- Edge / Playwright 三套页面回归 27 项通过（接口夹具）。375、1280、1440、1920 四尺寸截图 E:/dev/outputs/sc31-before 和 sc31-after。
- 下一步检查小罗盘与服务端计划状态。

### 小罗盘执行
- FloatingAssistant、ProjectPlanner、ToolInquiry、planner.ts。最近商品选择，确定性计划预览和确认，步骤时间线、取消和重试，按账号与商品在会话中只缓存最近计划 ID，重新取回服务端状态。只读模型查询显式确认，不发送写入凭据。
- Edge 直连本机 FastAPI 内存测试库，登录、选择项目、读取商品参数证据、执行确认、查看引用、刷新后恢复，在 375/1280/1440/1920 均通过。截图 E:/dev/outputs/plan{宽度}.png。Planner 单元 4 通过，取消重试使用接口模拟。未调用真实外部模型。
- 继续接入商品记忆与版本证据，运行全量回归。

### 商品资料与独立审查
- ProductProject / ProductMemory 对接 projects/{id}/memory 读、保存、删除，区分来源与失效标记。ExecutionDetails 与 AgentAuditCenter 将历史通过限定在受审版本，发现项增加原始段版本。
- 本地隔离 FastAPI + Edge 四宽度下，新增记忆、刷新读取、删除及未配置模型兼容模式通过。前端 335 项通过，Lint、vue-tsc、Vite 构建通过。后续补追踪明细和引用复制。
