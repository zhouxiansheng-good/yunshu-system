# 回合制RPG高保真复刻需求模板

**ID**: game-rpg-turn-based
**Layer**: L2 专业流程层
**继承**: `domain-templates/game/_base.md`（基础8维度）+ `game/rpg.md`（RPG 8维度）
**加载顺序**: `game/_base.md` → `game/rpg.md` → `game/rpg-turn-based.md`
**参考来源**: 阴阳师技术架构（Unity3D+Live2D+3D战斗场景）、Spine官方运行时文档、pixi-live2d-display、Howler.js、GDD艺术需求规范标准
**调研日期**: 2026-06-22

## 核心内容

- 6个扩展维度：角色表现/动画/音效/特效/UI动效/保真度分级
- 核心架构决策：Spine+Live2D共存方案（双canvas叠层）
- 保真度分级L1-L4（可玩原型到1:1复刻）
- 资产命名规范：type_category_subcategory_action_01
- 音效与动画帧必须同步（误差≤2帧）

### [FP] 核心本质之问（加载本模板时必答）
> 打断"做个类似XX的回合制"的类比推理。从基本事实重新推导：这个回合制RPG的策略深度在哪？每回合的决策空间是否足够支撑反复游玩？
> 标准定义 → `core/system.md` 标准触发块定义

## 需求维度清单

### 维度T1：角色表现方式 [必问]

- [ ] 角色在战斗中是2D还是3D表现？
- [ ] 如果2D：使用 Spine 骨骼动画 / Live2D / 逐帧精灵图 / 静态立绘+特效？
- [ ] 如果3D：使用 Three.js 低多边形 / 2.5D伪3D / 真3D模型？
- [ ] 角色立绘（非战斗界面）用什么技术？Live2D动态立绘 / 静态PNG？
- [ ] 角色有多少种状态动画？（idle / attack / skill / hit / death / victory / entry）
- [ ] 角色面朝方向？正面 / 侧面 / 斜45度 / 多方向？
- [ ] 角色有无觉醒/变身形态切换？切换有无过渡动画？

### 技术映射（基于2026年调研）

| 表现方式 | 推荐技术栈 | 关键约束 |
|---------|-----------|---------|
| Spine骨骼动画 | `spine-pixi-v8`（需PixiJS≥8.16） | 运行时major.minor必须与编辑器导出版本一致 |
| Live2D立绘 | Live2D Cubism SDK Web（独立canvas） | `pixi-live2d-display`仅支持PixiJS 6，与Spine冲突，需双canvas叠层 |
| 逐帧精灵图 | PixiJS `Spritesheet` + TexturePacker导出 | 帧率12-24fps，图集≤2048x2048 |
| 3D模型 | Three.js + GLB/FBX | 面数：主角≤30k tris，小怪≤5k tris |

### Spine + Live2D共存方案（核心架构决策）

- 方案E（推荐）：主渲染用PixiJS 8 + spine-pixi-v8，Live2D用官方Cubism SDK Web在独立canvas层渲染，CSS定位叠加
- 不可行方案：pixi-live2d-display（仅PixiJS 6）+ spine-pixi-v8（需PixiJS 8）= 版本冲突

### 维度T2：动画系统规格 [必问]

- [ ] 动画帧率标准？（逐帧12/24/30/60fps；骨骼动画运行时60fps）
- [ ] 每个角色需要哪些动画状态？（至少：idle/attack/skill/hit/death/victory）
- [ ] 动画状态机怎么设计？状态间转换条件是什么？
- [ ] 过渡混合时间？（idle↔attack: 0.05-0.1s；death: 0.2-0.4s）
- [ ] 循环动画首尾帧是否无缝衔接？
- [ ] 有无动画事件标注？（命中帧、特效触发帧、声音触发帧）
- [ ] 有无多轨道叠加动画？（如track0=身体动作，track1=面部表情）
- [ ] Spine导出格式：二进制`.skel`（推荐，体积小加载快）还是JSON？

### 动画验收标准模板

```
- [ ] 每个动画状态有明确命名（PascalCase：Idle/Walk/Attack_01）
- [ ] 所有状态间转换条件已定义且无死锁
- [ ] 转换过渡时间合理（攻击0.05-0.1s，死亡0.2-0.4s）
- [ ] 无动画"滑步"现象（脚部位移与地面同步）
- [ ] 循环动画首尾帧无缝衔接
- [ ] 动画权重混合无抖动/闪烁
- [ ] 关键帧上标注动画事件（命中帧、特效帧、声音帧）
```

### 维度T3：音效系统规格 [必问]

- [ ] BGM需求：几种场景音乐？（主菜单/战斗/胜利/失败/探索）
- [ ] BGM格式：OGG（Android/Web）+ M4A（iOS Safari）双格式？
- [ ] 音效分类：攻击音效/受击音效/技能音效/UI音效/环境音效？
- [ ] 音效格式：WAV（无损短音效）/ OGG（压缩）？
- [ ] 采样率：44.1kHz？
- [ ] 有无角色语音（VO）？日文/中文配音？
- [ ] 音效触发时机：与动画帧同步？（误差≤2帧）
- [ ] 有无3D空间音效需求？（PannerNode / Howler.spatial）
- [ ] 音量标准：BGM归一化-3dB峰值，SFX RMS -12~-18dB？
- [ ] BGM循环点：是否标注无缝循环？

### 技术选型

| 需求 | 推荐方案 | 说明 |
|------|---------|------|
| 基础音效播放 | Howler.js | 跨浏览器兼容98.7%，支持音频Sprites |
| 3D空间音效 | Howler.js spatial插件 / Web Audio API PannerNode | `sound.pos(x,y,z)`设置声源坐标 |
| 音频合成 | Web Audio API原生（OscillatorNode） | Howler.js不直接支持，需获取底层context |
| 音频Sprites | Howler.js sprite配置 | 单文件多片段，减少HTTP请求 |

### Howler.js音频Sprite示例

```javascript
var sfx = new Howl({
  src: ['sfx.mp3'],
  sprite: {
    attack: [0, 500],
    hit: [501, 800],
    skill: [801, 2000],
    ui_click: [2001, 2100]
  }
});
sfx.play('attack');
```

### 维度T4：技能特效与粒子系统 [必问]

- [ ] 技能特效类型：粒子系统 / 序列帧 / 混合？
- [ ] 粒子特效用什么引擎？`@pixi/particle-emitter` / Phaser Particle Emitter / 自制Canvas？
- [ ] 每个技能需要几个特效层？（起手特效 / 飞行体 / 命中爆炸 / 残留效果）
- [ ] 特效与动画帧的同步关系？（第几帧触发什么特效）
- [ ] 有无全屏特效？（屏幕震动 / 闪白 / 慢动作 / 定格）
- [ ] 有无镜头运动？（推拉 / 平移 / 旋转 / 缩放）
- [ ] 同屏粒子数量上限？（性能预算）
- [ ] 特效资源格式：序列帧图集 / 纯代码粒子参数？

### 粒子引擎对比

| 引擎 | 特性 | 适用场景 |
|------|------|---------|
| `@pixi/particle-emitter` | PixiJS生态原生，配置式 | PixiJS项目的标准选择 |
| Phaser 3.60+ Particle Emitter | WebGL实例化渲染，配套可视化编辑器 | Phaser项目 |
| 自制Canvas | 完全可控，性能可优化 | 特殊需求或极轻量项目 |

### 维度T5：UI与交互动效 [必问]

- [ ] UI面板切换有无过渡动画？（淡入淡出 / 滑动 / 缩放）
- [ ] 按钮点击有无反馈动画？（缩放 / 高亮 / 涟漪）
- [ ] 抽卡/召唤有无特殊演出动画？
- [ ] 伤害数字飘字有无动画？（上浮 / 缩放 / 颜色变化 / 暴击放大）
- [ ] 血条有无平滑过渡？（不是瞬间跳变）
- [ ] 技能冷却有无CD动画？（扇形遮罩 / 数字倒计时）
- [ ] 回合切换有无提示动画？（"你的回合" / "敌方回合"）
- [ ] 角色选择有无高亮反馈？（选中框 / 脉冲光圈）

### 维度T6：复刻保真度分级 [必问]

- [ ] 目标保真度等级？（见下表）

| 等级 | 名称 | 核心特征 | 资产工作量 | 典型场景 |
|------|------|---------|-----------|---------|
| L1 | 可玩原型 | 方块+文字，验证战斗数值 | 极低 | 数值验证 |
| L2 | 风格验证 | 关键角色有立绘、1个技能特效、基础音效 | 低 | 风格方向确认 |
| L3 | 高保真 | 所有角色有动画、所有技能有特效、音效齐全 | 高 | 接近原作体验 |
| L4 | 1:1复刻 | 像素级/帧级对齐原作，需参考视频逐帧对比 | 极高 | 完美复刻 |

### L4级1:1复刻的额外要求

- 必须提供参考视频/截图
- 必须执行帧级拆解（见explorer.md能力8：参考物逆向）
- 每个资产必须有对照参考
- 验收时必须与参考物并排对比

---

## 资产命名规范

### 命名公式

`type_category_subcategory_action_01`

### 标准缩写

| 缩写 | 含义 | 缩写 | 含义 |
|------|------|------|------|
| cha | character | mus | music |
| sfx | sound effect | vo | voice over |
| ui | user interface | gp | gameplay |
| eff | effect | bg | background |
| tex | texture | anim | animation |

### 命名示例

```
cha_onmyoji_attack_01           # 角色攻击动画
cha_onmyoji_portrait            # 角色立绘
eff_skill_fire_hit_01           # 火技能命中特效
sfx_attack_slash_01             # 攻击斩击音效
mus_battle_onmyoji_01           # 战斗BGM
ui_button_summon_click          # 召唤按钮点击音效
vo_onmyoji_skill_01             # 角色技能语音
bg_battle_shrine                # 神社战斗背景
```

### 反模式（禁止）

`clip_01`（无上下文）、`awesome_sound1`（缺下划线）、`music_battle_v3_final`（含版本号）

---

## 资产目录结构标准

```
assets/
├── characters/              # 角色资产
│   ├── heroes/              # 我方角色
│   │   └── [char_name]/
│   │       ├── [char_name].skel        # Spine骨骼（二进制）
│   │       ├── [char_name].atlas       # 图集描述
│   │       ├── [char_name].png         # 图集页
│   │       └── [char_name]_portrait.png # 静态立绘
│   ├── enemies/             # 敌方角色
│   └── npcs/                # NPC
├── effects/                 # 特效
│   ├── particles/           # 粒子参数
│   └── spritesheets/        # 序列帧特效
├── audio/                   # 音频
│   ├── mus/                 # 背景音乐
│   ├── sfx/                 # 音效
│   └── vo/                  # 语音
├── backgrounds/             # 场景背景
├── ui/                      # UI资产
│   ├── buttons/
│   ├── panels/
│   └── icons/
└── data/                    # 配置表
```

---

## 技术栈决策树

```
角色表现方式？
├─ 2D Spine骨骼动画
│  ├─ 渲染引擎：PixiJS 8 (≥8.16)
│  ├─ Spine运行时：spine-pixi-v8 (4.2)
│  ├─ 导出格式：二进制.skel + .atlas + .png
│  └─ ⚠️ 版本同步：运行时major.minor必须与编辑器一致
│
├─ 2D Live2D立绘
│  ├─ 渲染方案：Live2D Cubism SDK Web（独立canvas）
│  ├─ ⚠️ 不用pixi-live2d-display（仅PixiJS 6，与Spine冲突）
│  └─ Cubism Core：live2dcubismcore.min.js
│
├─ 2D逐帧精灵图
│  ├─ 渲染引擎：PixiJS 8 Spritesheet
│  ├─ 打包工具：TexturePacker
│  ├─ 帧率：12-24fps
│  └─ 图集尺寸：≤2048x2048
│
├─ 3D模型
│  ├─ 渲染引擎：Three.js
│  ├─ 模型格式：GLB（推荐）/ FBX
│  ├─ 面数预算：主角≤30k，小怪≤5k，Boss≤50k
│  └─ 贴图：PBR标准（Albedo/Normal/Roughness/Metallic）
│
└─ 混合方案（如阴阳师：3D战斗+Live2D立绘）
   ├─ 主渲染：PixiJS 8 + spine-pixi-v8（战斗）
   ├─ 叠层渲染：Live2D Cubism SDK Web（立绘，独立canvas）
   ├─ CSS定位叠加两层canvas
   └─ ⚠️ 这是架构最复杂方案，需额外规划渲染同步
```

### 音频技术选型

```
音效需求？
├─ 基础播放 → Howler.js（跨浏览器兼容98.7%）
├─ 3D空间音效 → Howler.js spatial插件 / Web Audio API PannerNode
├─ 音频合成 → Web Audio API原生（OscillatorNode）
├─ 音频Sprites → Howler.js sprite配置（单文件多片段）
└─ 复杂混音 → Web Audio API AudioMixer（BGM/SFX/VO分轨）
```

---

## 常见遗漏（容易忘但重要的）

- **音效与动画帧同步**：攻击音效必须在命中帧触发，不能在动画开始时触发
- **角色阴影**：战斗中角色有无脚下阴影？阴影是静态圆盘还是动态投影？
- **受击反馈**：受击时角色有无闪白/击退/抖动？闪白是全白还是红色？
- **死亡动画**：死亡后角色是消失还是留下尸体？消失是淡出还是碎裂？
- **技能释放演出**：技能释放时镜头有无推近？有无角色特写？
- **回合切换提示**：回合开始/结束有无视觉提示？（边框闪烁/文字弹出）
- **速度条/行动顺序显示**：回合制核心UI
- **Buff/Debuff图标**：状态效果有无可视化图标？图标有无堆叠层数显示？
- **战斗结算画面**：胜利/失败有无结算动画？经验/奖励有无飘字？
- **资源加载进度条**：资产较多时必须有加载界面，不能白屏等待
- **音频加载策略**：BGM预加载还是流式播放？音效预加载还是按需加载？
- **性能预算**：同屏角色数上限、同屏粒子数上限、Draw Call预算

---

## DoD维度（验收时必须覆盖）

### [AR] 对抗式验收（交付前必执行）
> 验收不只是逐条勾选。站在对立面：恶意玩家会怎么卡回合？状态机死锁/回合跳过/行动点溢出——至少找出1个可攻破点并修复后才算通过。
> 标准定义 → `core/system.md` 标准触发块定义

### 功能DoD（继承自rpg.md）
- [ ] 战斗系统可玩（回合制/速度条/技能释放/伤害计算/胜负判定）
- [ ] 角色系统完整（属性/等级/成长曲线已定义）
- [ ] 至少5个技能，主动被动都有

### 视觉DoD（本模板扩展）
- [ ] 角色表现方式已实现（不是纯色块，有贴图/骨骼/帧动画）
- [ ] 所有角色至少有idle/attack/hit/death四种动画状态
- [ ] 动画过渡使用混合（无硬切，除非设计要求）
- [ ] 循环动画首尾帧无缝衔接
- [ ] 无动画"滑步"现象

### 音效DoD（本模板扩展）
- [ ] 至少有BGM（战斗/菜单）和基础音效（攻击/受击/UI点击）
- [ ] 音效与动画帧同步（误差≤2帧）
- [ ] BGM有无缝循环点
- [ ] 音量已归一化（峰值-3dB，RMS -12~-18dB）

### 特效DoD（本模板扩展）
- [ ] 每个技能至少有1个特效（起手/命中/残留至少其一）
- [ ] 全屏特效（屏震/闪白）不卡顿
- [ ] 同屏粒子数在性能预算内

### UI动效DoD（本模板扩展）
- [ ] UI面板切换有过渡动画
- [ ] 伤害数字有飘字动画
- [ ] 血条有平滑过渡
- [ ] 技能CD有动画显示

### 保真度DoD（按目标等级）
- [ ] L1：战斗数值可验证
- [ ] L2：至少1个角色有完整立绘+1个技能特效+基础音效
- [ ] L3：所有角色有动画+所有技能有特效+音效齐全
- [ ] L4：与参考视频逐帧对比，关键帧对齐率≥90%
