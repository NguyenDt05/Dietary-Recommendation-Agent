"""Exercise the existing UI in an isolated, headless Chrome profile."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:18087")
    parser.add_argument("--chrome", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--graph-image", required=True, type=Path)
    args = parser.parse_args()
    if not args.base.startswith("http://127.0.0.1:"):
        parser.error("Use an isolated loopback instance")
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=args.chrome, headless=True)
        context = browser.new_context(viewport={"width": 1365, "height": 900})
        context.route("**/*", lambda route: route.continue_()
                      if route.request.url.startswith(args.base + "/") else route.abort())
        page = context.new_page()
        health = page.request.get(f"{args.base}/api/health").json()
        assert health["kg_backend"] == "neo4j"
        page.goto(args.base, wait_until="networkidle")
        expect(page.locator("#userSelect option")).to_have_count(1)
        page.locator('[data-tab="profile"]').click()
        for name, value in {"age": 55, "weight_kg": 62, "height_cm": 160}.items():
            page.locator(f'#profileForm input[name="{name}"]').fill(str(value))
        with page.expect_response(lambda result: "/profile" in result.url and result.request.method == "PUT") as save:
            page.locator('#profileForm button[type="submit"]').click()
        assert save.value.status == 200
        page.locator('[data-tab="recommend"]').click()
        page.locator('#recForm [name="g_pre"]').fill("135")
        with page.expect_response(lambda result: result.url.endswith("/recommendations")) as recommendation:
            page.locator('#recForm button[type="submit"]').click()
        good = recommendation.value.json()
        assert good["options"] and good["status"] in ("OK", "WARNING")
        expect(page.locator("#reportArea")).to_contain_text("Đề xuất chính")

        page.locator('#recForm [name="g_pre"]').fill("60")
        with page.expect_response(lambda result: result.url.endswith("/recommendations")) as blocked:
            page.locator('#recForm button[type="submit"]').click()
        blocked_body = blocked.value.json()
        assert blocked_body["status"] == "BLOCKED" and not blocked_body["options"]
        expect(page.locator("#reportArea")).to_contain_text("Hạ đường huyết")

        page.locator('[data-tab="chat"]').click()

        def chat(question):
            page.locator("#chatInput").fill(question)
            with page.expect_response(lambda result: result.url.endswith("/api/chat")) as sent:
                page.locator('#chatForm button[type="submit"]').click()
            return sent.value.json()

        graph = chat("Cơm gạo lứt trong đồ thị tri thức có đường giải thích nào?")
        assert graph["tool_calls"] == ["query_knowledge_graph"] and len(graph["kg_paths"][0]["nodes"]) == 5
        expect(page.locator("#chatMessages")).to_contain_text("note_whole_grains")
        expect(page.locator('#chatForm button[type="submit"]')).to_be_enabled()
        page.evaluate("window.scrollTo({top: 0, behavior: 'instant'})")
        page.screenshot(path=str(args.graph_image))

        page.locator("#newChatBtn").click()
        rag = chat("Phương pháp đĩa ăn chia đĩa thế nào?")
        assert rag["evidence"][0]["chunk_id"] == "note_plate_method#1"
        expect(page.locator("#chatMessages")).to_contain_text("note_plate_method#1")
        page.locator("#newChatBtn").click()
        missing = chat("Giá vé tàu cao tốc đi đảo Ánh Trăng bao nhiêu?")
        assert missing["status"] == "no_evidence"
        expect(page.locator("#chatMessages")).to_contain_text("chưa có đủ đoạn nguồn")
        result = {"chrome": browser.version, "health_backend": health["kg_backend"], "profile": save.value.status,
                  "recommendation": good["status"], "block": blocked_body["status"],
                  "graph_path": graph["kg_paths"][0], "rag_citation": rag["evidence"][0]["chunk_id"],
                  "missing": missing["status"]}
        browser.close()
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
