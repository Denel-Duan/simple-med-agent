"""Regression check for full navigation labels in narrow workspace columns."""
import argparse
import json
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding='utf-8')
LABELS=['首页','文献解析','目标处方推荐','处方性质预测','实验小助手','我的空间']


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--url',default='http://127.0.0.1:8504/')
    parser.add_argument('--output',type=Path,default=Path('docs/navigation-labels/preview'))
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge' if sys.platform=='win32' else None,headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1000})
        page.goto(args.url.rstrip('/')+'/?route=workspace',wait_until='domcontentloaded',timeout=45000)
        app=page.main_frame
        if '.streamlit.app' in args.url:
            for _ in range(40):
                frames=[f for f in page.frames if '/~/+/' in f.url]
                if frames:app=frames[0];break
                page.wait_for_timeout(1000)
        app.locator('.st-key-main-function-nav').wait_for(timeout=90000)
        skip=app.get_by_role('button',name='跳过教程',exact=True)
        if app!=page.main_frame:
            app.frame_element().evaluate('(el)=>el.dataset.rhdlAppFrame="true"')
            skip=page.frame_locator('iframe[data-rhdl-app-frame="true"]').get_by_role('button',name='跳过教程',exact=True)
        page.add_locator_handler(skip,lambda locator:locator.click())
        # Opening the existing settings sidebar reproduces the cramped home-page row.
        expand=app.locator('[data-testid="stSidebarCollapsedControl"] button, [data-testid="stExpandSidebarButton"]')
        for i in range(expand.count()):
            if expand.nth(i).is_visible():expand.nth(i).click();break
        result=[]
        for width in [1920,1440,1280,390]:
            page.set_viewport_size({'width':width,'height':1000})
            for route in ['首页','处方性质预测','目标处方推荐']:
                nav=app.locator('.st-key-main-function-nav')
                button=nav.get_by_role('button',name=route,exact=True)
                if button.count():button.click()
                nav.get_by_role('button',name='● '+route,exact=True).wait_for(timeout=30000)
                if route=='首页':
                    app.locator('.feature-card').first.wait_for(timeout=30000)
                else:
                    app.get_by_role('heading',name=route,exact=True).wait_for(timeout=30000)
                page.wait_for_timeout(650)
                app.locator('[data-testid="stMain"]').evaluate('(el)=>el.scrollTop=0')
                data=nav.get_by_role('button').evaluate_all('''buttons=>buttons.map(b=>{
                    const r=b.getBoundingClientRect();let range=document.createRange();range.selectNodeContents(b);
                    const t=range.getBoundingClientRect();const p=b.querySelector('p');
                    return {text:b.innerText.trim(),fully_fits:t.left>=r.left-1&&t.right<=r.right+1&&t.top>=r.top-1&&t.bottom<=r.bottom+1,
                      no_ellipsis:!p||getComputedStyle(p).textOverflow!=='ellipsis',width:r.width,height:r.height}
                })''')
                assert len(data)==6,data
                assert [v['text'].removeprefix('● ') for v in data]==LABELS,data
                assert any(v['text']=='● '+route for v in data),data
                assert all(v['fully_fits'] and v['no_ellipsis'] for v in data),data
                result.append(dict(width=width,page=route,labels=data))
                if width in [1440,390] and route=='首页':
                    page.screenshot(path=str(args.output/f'home_{width}.png'),full_page=True)
        assert not app.locator('[data-testid="stException"]').count()
        report=dict(status='PASS',url=args.url,layouts_checked=len(result),complete_labels=True,
                    sidebar_open_tested=True,checks=result)
        (args.output/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({k:v for k,v in report.items() if k!='checks'}),flush=True)
        browser.close()


if __name__=='__main__':main()
