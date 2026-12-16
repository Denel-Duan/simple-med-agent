"""Browser checks for the public guest workflows (local preview by default)."""
import argparse
import json
from pathlib import Path
import sys

import pandas as pd
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:8502/')
    parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[1]/'docs/ui/preview')
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge' if sys.platform=='win32' else None,headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1100},accept_downloads=True)
        page.goto(args.url.rstrip('/')+'/?route=workspace',wait_until='domcontentloaded',timeout=45000)
        app=page.main_frame
        if '.streamlit.app' in args.url:
            for _ in range(40):
                frames=[f for f in page.frames if '/~/+/' in f.url]
                if frames:app=frames[0];break
                page.wait_for_timeout(2000)
        nav=app.get_by_role('button',name='处方性质预测',exact=True)
        nav.wait_for(timeout=90000)
        skip=app.get_by_role('button',name='跳过教程',exact=True)
        handler_skip=skip
        if app!=page.main_frame:
            app.frame_element().evaluate('(el)=>el.dataset.rhdlAppFrame="true"')
            handler_skip=page.frame_locator('iframe[data-rhdl-app-frame="true"]').get_by_role('button',name='跳过教程',exact=True)
        page.add_locator_handler(handler_skip,lambda locator:locator.click())
        nav.click()
        app.get_by_role('button',name='运行预测',exact=True).wait_for(timeout=60000)
        page.wait_for_timeout(1200)
        app.get_by_text('预测摘要',exact=True).wait_for(timeout=60000)
        assistant=app.locator('.st-key-core-workspace-assistant')
        workspace=app.locator('.st-key-core-workspace-content')
        assistant.get_by_role('textbox',name='输入问题',exact=True).wait_for()
        content_box,chat_box=workspace.bounding_box(),assistant.bounding_box()
        assert chat_box['x']>=content_box['x']+content_box['width']-2, (content_box,chat_box)
        app.get_by_role('button',name='运行预测',exact=True).click()
        app.get_by_text('12.32 nm',exact=True).wait_for(timeout=60000)
        app.get_by_role('button',name='下载处方和预测',exact=True).wait_for()
        page.wait_for_timeout(500)
        size_value=app.locator('.st-key-tier1-forward-result-panel [data-testid="stMetricValue"]').first
        assert size_value.evaluate('(el)=>el.scrollWidth<=el.clientWidth+1'), 'Predicted size is clipped'
        app.locator('[data-testid="stMain"]').evaluate('(el)=>el.scrollTop=0')
        page.screenshot(path=str(args.output/'forward_desktop.png'),full_page=True)
        with page.expect_download() as pending:
            app.get_by_role('button',name='下载处方和预测',exact=True).click()
        pending.value.save_as(str(args.output/'forward.csv'))
        assert app.get_by_text('12.32 nm',exact=True).count()
        app.get_by_role('spinbutton',name='胆固醇比例（相对 Apo，摩尔比）',exact=True).fill('1')
        app.get_by_role('spinbutton',name='胆固醇比例（相对 Apo，摩尔比）',exact=True).press('Tab')
        app.get_by_text('输入已改变：以下为上次计算结果，请重新运行预测。',exact=True).wait_for()
        app.locator('[data-testid="stMain"]').evaluate('(el)=>el.scrollTop=0')
        page.screenshot(path=str(args.output/'forward_previous_result.png'),full_page=True)
        app.get_by_role('button',name='目标处方推荐',exact=True).click()
        app.get_by_role('button',name='生成推荐处方',exact=True).wait_for(timeout=60000)
        assert assistant.get_by_role('textbox',name='输入问题',exact=True).count()==1
        app.get_by_role('button',name='生成推荐处方',exact=True).click()
        download=app.get_by_role('button',name='下载候选与完整输入',exact=True)
        download.wait_for(timeout=60000)
        with page.expect_download() as pending:download.click()
        pending.value.save_as(str(args.output/'candidates.csv'))
        candidates=pd.read_csv(args.output/'candidates.csv')
        assert candidates.recommendation_mode.eq('conservative').all()
        assert candidates.size_in_range_support.ge(.8).all() and candidates.p_discoidal.ge(.8).all()
        app.locator('[data-testid="stMain"]').evaluate('(el)=>el.scrollTop=0')
        page.screenshot(path=str(args.output/'inverse_desktop.png'),full_page=True)
        # Wide technical inputs stay in the downloadable details, rather than the overview.
        assert app.get_by_role('button',name='下载候选与完整输入',exact=True).count()
        app.get_by_role('spinbutton',name='目标最小粒径（nm）',exact=True).fill('200')
        app.get_by_role('spinbutton',name='目标最小粒径（nm）',exact=True).press('Tab')
        page.wait_for_timeout(1000)
        app.get_by_role('spinbutton',name='目标最大粒径（nm）',exact=True).fill('300')
        app.get_by_role('spinbutton',name='目标最大粒径（nm）',exact=True).press('Tab')
        page.wait_for_timeout(1000)
        app.get_by_role('button',name='生成推荐处方',exact=True).click()
        app.get_by_text('当前目标没有候选通过保守筛选，本次不推荐。',exact=True).wait_for()
        app.get_by_role('button',name='下载候选与完整输入',exact=True).wait_for(state='hidden')
        app.get_by_role('combobox',name='查看候选配比与参考处方',exact=True).wait_for(state='hidden')
        page.wait_for_timeout(500)
        app.locator('[data-testid="stMain"]').evaluate('(el)=>el.scrollTop=0')
        page.screenshot(path=str(args.output/'inverse_empty.png'),full_page=True)
        page.set_viewport_size({'width':390,'height':844})
        app.get_by_role('button',name='处方性质预测',exact=True).click()
        app.get_by_text('输入已改变：以下为上次计算结果，请重新运行预测。',exact=True).wait_for()
        app.locator('[data-testid="stMain"]').evaluate('(el)=>el.scrollTop=0')
        page.screenshot(path=str(args.output/'forward_mobile.png'),full_page=True)
        content_box,chat_box=workspace.bounding_box(),assistant.bounding_box()
        assert chat_box['y']>=content_box['y']+content_box['height']-2, (content_box,chat_box)
        assert not app.locator('[data-testid="stException"]').count()
        status=dict(status='PASS',url=args.url,forward_default_nm=12.32,CSV_downloads=True,
            downloads_keep_results=True,dirty_input_explicit=True,navigation_restores_draft_and_result=True,
            conservative_candidate_ids=candidates.candidate_id.tolist(),empty_recommendation=True,
            mobile_viewport_width=390,persistent_right_chat=True,mobile_chat_below_workspace=True)
        (args.output/'browser_verification.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
        print(json.dumps(status),flush=True)
        browser.close()


if __name__=='__main__':main()
