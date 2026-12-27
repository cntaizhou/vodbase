# -*- coding: utf-8 -*-
"""把 Postiz 前端里未走 i18n 的硬编码英文界面文案替换为中文。
用法: python translate_zh.py <frontend-src 目录>
本文件是千幕对本机自托管 Postiz（AGPL-3.0）的本地化修改说明与补丁脚本。
"""
import re
import sys
from pathlib import Path

ATTRS = {
    "API Key": "API 密钥",
    "API key": "API 密钥",
    "Active users per source": "各来源活跃用户数",
    "Announcement Color": "公告颜色",
    "App picture": "应用图标",
    "Aspect Ratio": "宽高比",
    "Auto add signature?": "自动添加签名？",
    "Autogenerate content": "自动生成内容",
    "Background (applies to text-only posts shorter than 130 characters, without a link preview URL)": "背景（仅适用于少于 130 个字符、无链接预览的纯文字帖）",
    "Bot Picture": "机器人头像",
    "Call to Action": "行动号召",
    "Call to Action URL": "行动号召链接",
    "Canonical Link": "规范链接",
    "Categories": "分类",
    "Channel": "频道",
    "Code": "兑换码",
    "Community": "社区",
    "Company": "公司",
    "Connected accounts per social": "各社交平台已连接账号数",
    "Connected clients (all clients combined)": "已连接客户端（全部合计）",
    "Connected clients per name": "各名称已连接客户端数",
    "Coupon Code (optional)": "优惠券码（可选）",
    "Cover picture": "封面图",
    "Current thumbnail": "当前缩略图",
    "Custom min": "自定义分钟",
    "Delay": "延迟",
    "Describe the image/video content...": "描述图片/视频内容…",
    "Describe what your app does": "描述你的应用用途",
    "Email": "邮箱",
    "End Date": "结束日期",
    "End Time (optional)": "结束时间（可选）",
    "Enter a name for this set": "输入这组的名称",
    "Enter your code": "输入兑换码",
    "Event Title": "活动标题",
    "Event name": "活动名称",
    "Feedback": "反馈",
    "Flair": "标签",
    "Full GitHub URL": "完整 GitHub 链接",
    "Generate Captions": "生成字幕",
    "Generate Picture?": "生成图片？",
    "Go to next page": "下一页",
    "Go to previous page": "上一页",
    "Graduation Strategy": "推广策略",
    "Instance URL": "实例地址",
    "Integrations": "集成",
    "Link URL": "链接地址",
    "Logo": "标志",
    "Made for kids": "面向儿童",
    "Media": "媒体",
    "Message Type": "消息类型",
    "My Application": "我的应用",
    "Name": "名称",
    "New Password": "新密码",
    "Next slide": "下一张",
    "No channels": "没有频道",
    "Open menu": "打开菜单",
    "Password": "密码",
    "Pick time": "选择时间",
    "Post To": "发布到",
    "Post Type": "帖子类型",
    "Postiz Tutorial": "Postiz 教程",
    "Posts published per social": "各平台已发布帖子数",
    "Preview": "预览",
    "Previous slide": "上一张",
    "Privacy Status": "隐私状态",
    "Prompt": "提示词",
    "Redeem Online URL (optional)": "在线兑换链接（可选）",
    "Repeat Password": "重复密码",
    "Role": "角色",
    "Search Channel": "搜索频道",
    "Search Community": "搜索社区",
    "Search Subreddit": "搜索 Subreddit",
    "Select Channel": "选择频道",
    "Select Company": "选择公司",
    "Select Forum": "选择论坛",
    "Select Group": "选择群组",
    "Select Label": "选择标签",
    "Select List": "选择列表",
    "Select Pin Color": "选择图钉颜色",
    "Select Template": "选择模板",
    "Select a team": "选择团队",
    "Select board": "选择画板",
    "Select organization": "选择组织",
    "Select publication": "选择发布位置",
    "Select type": "选择类型",
    "Set Name": "分组名称",
    "Settings > Agents / Dev on your instance": "你实例中的「设置 > 代理 / 开发者」",
    "Should we sync the current last post?": "是否同步当前最后一条帖子？",
    "Social media scheduler": "社交媒体排期工具",
    "Source URL": "来源链接",
    "Start Date": "开始日期",
    "Start Time (optional)": "开始时间（可选）",
    "Status": "状态",
    "Subject": "主题",
    "Subreddit": "Subreddit",
    "Subtitle": "副标题",
    "Tags": "标签",
    "Tags (Maximum 4)": "标签（最多 4 个）",
    "Terms & Conditions (optional)": "条款与条件（可选）",
    "Title": "标题",
    "Title (optional)": "标题（可选）",
    "Topics": "话题",
    "Total connected accounts": "已连接账号总数",
    "Total posts published": "已发布帖子总数",
    "Type your image generation prompt here...": "在这里输入图片生成提示词…",
    "URL": "链接",
    "Unique channels - published": "独立频道数 - 已发布",
    "Unique channels - published (all platforms combined)": "独立频道数 - 已发布（全部平台合计）",
    "Unique channels - scheduled": "独立频道数 - 已排期",
    "Unique channels - scheduled (all platforms combined)": "独立频道数 - 已排期（全部平台合计）",
    "Unique users - active (all sources combined)": "独立用户数 - 活跃（全部来源合计）",
    "Unique users - published": "独立用户数 - 已发布",
    "Unique users - published (all platforms combined)": "独立用户数 - 已发布（全部平台合计）",
    "Unique users - scheduled": "独立用户数 - 已排期",
    "Unique users - scheduled (all platforms combined)": "独立用户数 - 已排期（全部平台合计）",
    "Valid until...": "有效期至…",
    "Verified account": "已认证账号",
    "WordPress Tags": "WordPress 标签",
    "Write the user details": "填写用户详情",
    "Write your signature...": "输入你的签名…",
}

TEXTS = {
    "Access your integrations and channels": "访问你的集成和频道",
    "Actions": "操作",
    "Add": "添加",
    "Add a set": "添加分组",
    "Add a thread finisher": "添加串推结尾",
    "Admin Stats": "管理统计",
    "After posting you fill find a notification inside your Inbox about your post (not content studio)": "发布后你会在收件箱收到关于该帖子的通知（不是内容工作室）",
    "All platforms": "所有平台",
    "Alt Text (for accessibility)": "替代文本（无障碍）",
    "Apply": "应用",
    "Apply 50% discount for 3 months": "享受 3 个月 5 折优惠",
    "Authorization Error": "授权错误",
    "Authorize": "授权",
    "Back": "返回",
    "Cancel": "取消",
    "Cancel my subscription": "取消我的订阅",
    "Clear": "清除",
    "Clear filters": "清除筛选",
    "Comments": "评论",
    "Copy": "复制",
    "Copy Code": "复制代码",
    "Copy Debug Code": "复制调试代码",
    "Count": "数量",
    "Create and schedule posts on your behalf": "代表你创建并排期发布帖子",
    "Created": "已创建",
    "DO NOT CLOSE THIS WINDOW!": "请不要关闭此窗口！",
    "Date Metrics": "日期指标",
    "Deny": "拒绝",
    "Developers": "开发者",
    "Draft": "草稿",
    "Email contains": "邮箱包含",
    "End trial and pay now": "结束试用并立即付款",
    "Error Details": "错误详情",
    "Errors": "错误",
    "Event Details": "活动详情",
    "Failed to load errors.": "加载错误失败。",
    "Failed to load stats.": "加载统计失败。",
    "Founder": "创始人",
    "From": "从",
    "From Gallery": "从媒体库选择",
    "Generate": "生成",
    "Generate Video": "生成视频",
    "Generate Voice From My Post Text": "用帖子文字生成语音",
    "Grab a coffee and relax, this may take a while...": "喝杯咖啡放松一下，这可能需要一些时间…",
    "Group": "群组",
    "Horizontal (Normal Post)": "横版（普通帖子）",
    "Images (max 3)": "图片（最多 3 张）",
    "Like": "点赞",
    "Loading voices...": "正在加载音色…",
    "Loading...": "加载中…",
    "Login to use the wizard to generate API code": "登录后使用向导生成 API 代码",
    "Manage your content sets for easy reuse across posts.": "管理你的内容分组，方便在多条帖子中复用。",
    "Message": "消息",
    "Most relevant": "最相关",
    "My Timeline": "我的时间线",
    "News Feed": "动态消息",
    "Next": "下一页",
    "No Integrations Yet": "还没有集成",
    "No data for this timeframe.": "此时间段没有数据。",
    "No errors found.": "未发现错误。",
    "No results found": "没有找到结果",
    "Offer Details": "优惠详情",
    "Organization": "组织",
    "Over": "超过",
    "Pending": "待发布",
    "Per page": "每页",
    "Platform": "平台",
    "Please add at least one Subreddit from the settings": "请先在设置中至少添加一个 Subreddit",
    "Please wait...": "请稍候…",
    "Post ID": "帖子 ID",
    "Postiz To Grow Their Social Presence": "Postiz 拓展社交媒体影响力",
    "Postiz does not take responsibility for any issues arising or account termination due to the use of this method.": "因使用此方法产生的任何问题或账号封禁，Postiz 不承担责任。",
    "Previous": "上一页",
    "Primary": "主",
    "Private": "私密",
    "Publish": "发布",
    "Read your post analytics": "查看你的帖子分析",
    "Remove delay": "移除延迟",
    "Reply": "回复",
    "Repost": "转发",
    "Save": "保存",
    "Save Changes": "保存更改",
    "Save Set": "保存分组",
    "See Tweet": "查看推文",
    "See the power of Postiz (click here)": "了解 Postiz 的强大功能（点击这里）",
    "Select Avatar": "选择头像",
    "Select Frame": "选择画面",
    "Select Organization": "选择组织",
    "Select Voice": "选择音色",
    "Select a Voice": "选择音色",
    "Send": "发送",
    "Set": "确认",
    "Share": "分享",
    "Sign in to Postiz": "登录 Postiz",
    "Subscribe": "订阅",
    "This application is requesting access to your Postiz account. It will be able to:": "此应用正在请求访问你的 Postiz 账号，它可以：",
    "This provider has no configurable settings.": "此平台没有可配置的设置。",
    "This user is already activated,": "该用户已经激活，",
    "Thumbnail:": "缩略图：",
    "To": "到",
    "Unknown Error first": "未知错误优先",
    "Unknown errors only": "仅显示未知错误",
    "Use": "使用",
    "Use self-hosted": "使用自托管实例",
    "User / Org": "用户 / 组织",
    "Users": "用户",
    "Vertical (Stories, Reels)": "竖版（快拍、短视频）",
    "View": "查看",
    "Voice to generate": "用于生成的音色",
    "Wallet": "钱包",
    "We don't have autocomplete for this social media": "我们暂不支持此社交平台的自动补全",
    "We will store your cookies securely to facilitate the connection.": "我们会安全地保存你的 Cookie 以便连接。",
    "Would you accept 50% discount for 3 months instead? 🙏🏻": "是否改为接受 3 个月 5 折优惠？🙏🏻",
    "You & 12 other": "你和另外 12 人",
    "You can also track the progress directly in HeyGen Dashboard.": "你也可以直接在 HeyGen 仪表盘中查看进度。",
    "You do not have access to this page.": "你没有权限访问此页面。",
    "Your browser does not support the video tag.": "你的浏览器不支持 video 标签。",
    "Your instance has to be reachable from the internet over https.": "你的实例必须能通过 HTTPS 从公网访问。",
    "Your trial has ended and your plan's first payment was charged.": "你的试用已结束，套餐首笔费用已扣除。",
    "click here": "点击这里",
    "1 reply": "1 条回复",
    "20 Comments": "20 条评论",
    "4 Comments": "4 条评论",
    "8 Likes": "8 个赞",
    "8 Reposts": "8 次转发",
    "2,871 followers": "2,871 位粉丝",
    "16.7M subscribers": "1670 万订阅者",
}

# 兜底：纯字符串消息
PLAIN = {
    "Connection link not found": "没有找到连接链接",
    "Could not connect to the platform": "无法连接到该平台",
    "Failed to load credits": "加载额度失败",
    "Failed to load errors": "加载错误失败",
    "Failed to load invoices": "加载账单失败",
    "Failed to load renewal date": "加载续费日期失败",
    "Failed to load stats": "加载统计失败",
}


def apply_text(content: str) -> tuple[str, int]:
    changed = 0

    def repl(m: re.Match) -> str:
        nonlocal changed
        raw = m.group(1)
        norm = " ".join(raw.split())
        if norm not in TEXTS:
            return m.group(0)
        zh = TEXTS[norm]
        if not zh or zh == norm:
            return m.group(0)
        lead = raw[: len(raw) - len(raw.lstrip())]
        trail = raw[len(raw.rstrip()) :]
        changed += 1
        return ">" + lead + zh + trail + "<"

    content = re.sub(r">([^<>{}]*)<", repl, content)

    def attr_repl(m: re.Match) -> str:
        nonlocal changed
        kind, quote, value = m.group(1), m.group(2), m.group(3)
        if value in ATTRS and ATTRS[value] != value:
            changed += 1
            return f"{kind}={quote}{ATTRS[value]}{quote}"
        return m.group(0)

    content = re.sub(r"\b(placeholder|title|aria-label|alt|label)=([\"'])([^\"']*)\2", attr_repl, content)
    for en, zh in PLAIN.items():
        if en in content:
            content = content.replace(en, zh)
            changed += 1
    return content, changed


def main() -> int:
    root = Path(sys.argv[1]).resolve()
    total = 0
    files = 0
    for p in sorted(root.rglob("*.tsx")):
        original = p.read_text(encoding="utf-8", errors="ignore")
        updated, n = apply_text(original)
        if n:
            p.write_text(updated, encoding="utf-8")
            total += n
            files += 1
    print(f"files={files} replacements={total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# 手工补充补丁（登录页右侧宣传语、登录后向导提示等）已包含在 deploy/postiz/zh-patch/files/ 覆盖文件中；
# 重建流程：解出官方镜像的 /app/apps/frontend/src 与 /app/libraries/react-shared-libraries/src/translation，
# 运行本脚本处理 frontend-src，再用 files/ 下文件覆盖，随后复制进容器并执行 next build。
