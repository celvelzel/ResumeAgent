from pathlib import Path
from playwright.sync_api import sync_playwright

out=Path('dist')
with sync_playwright() as pw:
 b=pw.chromium.launch()
 for width in (1440,390,768,320,650):
  p=b.new_page(viewport=dict(width=width,height=960 if width>900 else 844))
  p.set_default_timeout(2500)
  p.on('pageerror',lambda e:print(e))
  p.goto(Path('dist/index.html').resolve().as_uri()+'?demo')
  def click(label):
   p.get_by_role('button',name=label,exact=True).first.click()
  def check(name):
   assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),(name,width)
   if width in (390,1440):p.screenshot(path=out/f'{name}{width}.png',full_page=True)
  check('home')
  click('继续编辑')
  p.locator('.sentence').nth(1).click()
  check('editor')
  click('采用建议')
  assert 'V3' in p.locator('.switch').inner_text()
  if width<=1000:click('正文')
  p.locator('[aria-label=上移经历]').nth(1).click()
  assert '12' in p.locator('.sentence').first.inner_text()
  click('查看审查')
  check('review')
  click('待审预览')
  check('preview')
  if width<=1000:click('打开导航')
  click('工作台')
  click('新建任务')
  p.fill('[name=role]','工程师')
  p.fill('[name=org]','测试团队')
  click('创建任务')
  check('library')
  click('选择岗位经历')
  check('job')
  p.locator('input[type=checkbox]').first.uncheck()
  click('编辑草稿')
  assert p.locator('.sentence').count()==2
  p.keyboard.press('Control+k')
  p.fill('dialog input','星河')
  p.locator('dialog .item').click()
  assert 'V4' in p.locator('.switch').inner_text()
  print(width,'OK')
  p.close()

