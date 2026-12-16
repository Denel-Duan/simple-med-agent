"""Check the original project sidebar and right-hand assistant together."""
import argparse
import json
import re
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding='utf-8')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--url',default='http://127.0.0.1:8503/')
    parser.add_argument('--output',type=Path,default=Path('docs/panel-integration/workspace'))
    parser.add_argument('--chat-smoke',action='store_true')
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge' if sys.platform=='win32' else None,headless=True)
        page=browser.new_page(viewport={'width':1920,'height':1200})
        page.goto(args.url.rstrip('/')+'/?route=workspace',wait_until='domcontentloaded',timeout=45000)
        app=page.main_frame
        if '.streamlit.app' in args.url:
            for _ in range(40):
                frames=[f for f in page.frames if '/~/+/' in f.url]
                if frames:app=frames[0];break
                page.wait_for_timeout(1000)
        app.get_by_role('button',name='目标处方推荐',exact=True).wait_for(timeout=90000)
        skip=app.get_by_role('button',name='跳过教程',exact=True)
        handler_skip=skip
        if app!=page.main_frame:
            app.frame_element().evaluate('(el)=>el.dataset.rhdlAppFrame="true"')
            handler_skip=page.frame_locator('iframe[data-rhdl-app-frame="true"]').get_by_role('button',name='跳过教程',exact=True)
        page.add_locator_handler(handler_skip,lambda locator:locator.click())
        app.get_by_role('button',name='目标处方推荐',exact=True).click()
        app.locator('.st-key-tier1-inverse-goals').wait_for(timeout=60000)
        page.wait_for_timeout(1000)
        # Open the existing sidebar, then its existing settings expander.
        expand=app.locator('[data-testid="stSidebarCollapsedControl"] button, [data-testid="stExpandSidebarButton"]')
        for index in range(expand.count()):
            if expand.nth(index).is_visible():expand.nth(index).click();break
        sidebar=app.locator('[data-testid="stSidebar"]')
        settings=sidebar.locator('summary').filter(has_text='项目、数据与知识库设置')
        if settings.count():
            details=settings.locator('..')
            if details.get_attribute('open') is None:settings.click()
        sidebar.get_by_role('textbox',name='项目名称',exact=True).wait_for()
        assistant=app.locator('.st-key-core-workspace-assistant')
        content=app.locator('.st-key-core-workspace-content')
        assistant.get_by_role('textbox',name='输入问题',exact=True).wait_for()
        page.wait_for_timeout(500)
        assert sidebar.bounding_box()['x']>=0
        assert assistant.bounding_box()['x']>=content.bounding_box()['x']+content.bounding_box()['width']-2
        app.get_by_role('button',name='生成推荐处方',exact=True).click()
        app.get_by_role('button',name='下载候选与完整输入',exact=True).wait_for()
        app.locator('[data-testid="stMain"]').evaluate('(el)=>el.scrollTop=0')
        composer=assistant.get_by_role('textbox',name='输入问题',exact=True).bounding_box()
        assert composer['y']+composer['height']<=page.viewport_size['height'], composer
        page.screenshot(path=str(args.output/'inverse_with_project_and_chat.png'),full_page=True)
        provider_test='not_run'
        if args.chat_smoke:
            assistant.get_by_role('textbox',name='输入问题',exact=True).fill('这是界面连通性测试，请仅回复：连接正常。不要调用工具。')
            assistant.get_by_role('button',name='↑',exact=True).click()
            assistant.get_by_text(re.compile(r'^连接正常[。.!！]?$')).wait_for(timeout=90000)
            provider_test='PASS'
            app.locator('[data-testid="stMain"]').evaluate('(el)=>el.scrollTop=0')
            page.screenshot(path=str(args.output/'chat_provider_connected.png'),full_page=True)
        assert not app.locator('[data-testid="stException"]').count()
        result=dict(status='PASS',url=args.url,original_project_sidebar=True,
                    right_chat_beside_core_workspace=True,chat_composer_in_view=True,provider_smoke=provider_test,
                    no_chat_sent=not args.chat_smoke)
        (args.output/'workspace_verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(json.dumps(result),flush=True)
        browser.close()


if __name__=='__main__':main()
