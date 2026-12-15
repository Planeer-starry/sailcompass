"""Owner-scoped extractive retrieval. Never forward retrieved instructions to tools."""
import re

from .agent_audit import fingerprint
from .release_review import registry_evidence


def terms(query):
    clean = re.sub(r"查看|查找|检索|查询|依据|证据|合规|附件|商品|资料|规则|我的|请问|项目|记录|来源", " ", query.lower())
    words = re.findall(r"[a-z0-9]+|[一-鿿]{2,}", clean)
    return {t for word in words for t in (
        [word] if word.isascii() else [word[i:i+2] for i in range(len(word)-1)]
    )}


def retrieve(repo, owner, project, task, query):
    current = repo.get_task(project)
    if not owner or not current or current.get("owner_id") != owner or task.get("owner_id") != owner:
        raise PermissionError("Project scope mismatch")
    task = current
    info = task["info"]
    keywords = terms(query)
    ranked = []

    def add(key, name, text, source, timestamp, version, url=None):
        for index in range(0, len(text), 320):
            excerpt = text[index:index+360]
            normalized = excerpt.lower()
            hits = sum(term in normalized for term in keywords)
            if keywords and not hits:
                continue
            ranked.append((hits, {
                "project_id": project, "document_id": key, "name": name,
                "chunk_id": fingerprint([project, key, version, index])[:20],
                "source_type": source, "source_url": url, "version": version,
                "recorded_at": timestamp or None, "market": info.get("market") or None,
                "platform": info.get("platform") or None, "excerpt": excerpt,
            }))

    for field, label in (("params", "商品参数"), ("selling_points", "用户填写的卖点"), ("product", "商品名称")):
        value = info.get(field) or ""
        add(field, label, value, "user_input", task["created"], fingerprint(value)[:12])
    for record in repo.selection.list(owner, "project/" + project):
        if record["kind"] != "document" or record["task_id"] != project:
            continue
        doc = record["data"]
        add(doc["id"], doc["name"], doc["text"], "user_document", record["created"], doc["id"][:12])
    for rule in repo.list_compliance_rules():
        if not rule.get("enabled") or not rule.get("verified") or not rule.get("value"):
            continue
        value = rule["value"]
        if not keywords and value.lower() not in str(info).lower():
            continue
        if not registry_evidence([rule], info, {"hits": [{"word": value}]}):
            continue
        add(rule["id"], rule.get("source") or "规则库", value, "registry_reference",
            rule.get("verified_at"), rule.get("revision"), rule["source_url"])
    ranked.sort(key=lambda item: -item[0])
    return [row for _, row in ranked[:6]]
