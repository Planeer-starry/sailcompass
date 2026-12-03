"""五 kind 生图提示词模板常量（M24 提示词唯一规范数据源）。

纯数据模块：无逻辑、无 IO。文案逐字冻结于 design.md C-TEMPLATES@1，
不得改写；消费方对未知 kind 以 IMAGE_TEMPLATES.get(kind, IMAGE_TEMPLATES["scene"]) 回退。
"""

IMAGE_TEMPLATES: dict[str, dict[str, str]] = {
    "main": {
        "role": "商品主图，主体居中，干净背景，适合平台首图",
        "composition": "商品居中，占画面 85%，完整入画不裁切",
        "background": "纯白色无缝背景（RGB 255,255,255）",
        "lighting": "softbox 主光加 strip light 侧光，主体上一条清晰 strip highlight，底部干净接触阴影",
        "forbidden": "无道具、无文字、无水印、无边框、无 logo、无虚构认证标识",
        "size": "1024x1024",
    },
    "detail": {
        "role": "商品详情介绍长图，纵向构图，可留出卖点分区空白，适合电商详情页",
        "composition": "商品偏左侧三分之一，对侧保留大面积干净留白，留白区无纹理、无高对比元素",
        "background": "留白区供后期叠加卖点文案",
        "lighting": "柔和侧光加浅景深，突出主体真实质感",
        "forbidden": "画面里不生成任何文字、标签、箭头、水印",
        "size": "768x1344",
    },
    "detail_square": {
        "role": "商品详情介绍图，方形构图，可留出卖点分区空白，适合电商详情页",
        "composition": "商品偏左下放置，其余面积保留干净留白，留白区无纹理、无高对比元素",
        "background": "方形画幅，留白区供后期叠加卖点文案",
        "lighting": "柔和侧光加浅景深，突出主体真实质感",
        "forbidden": "画面里不生成任何文字、标签、箭头、水印",
        "size": "1024x1024",
    },
    "scene": {
        "role": "电商产品场景图",
        "composition": "商品在真实场景中，与其他参照物保持合理物理尺度，商品仍是视觉主体且清晰",
        "background": "真实使用场景，环境可信、不喧宾夺主",
        "lighting": "自然光，窗边柔和侧光",
        "forbidden": "不把商品放大成巨物、不缩小成玩具、不变形、不生成文字与 logo",
        "size": "1024x1024",
    },
    "other": {
        "role": "电商商品图，按描述生成",
        "composition": "商品为画面唯一主体，构图简洁",
        "background": "背景按描述决定，保持干净不喧宾夺主",
        "lighting": "柔和均匀光线，突出主体",
        "forbidden": "无文字、无水印、无边框、无 logo",
        "size": "1024x1024",
    },
}