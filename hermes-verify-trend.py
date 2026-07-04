
import compileall, sys, os, json, io

# 1. Compile
ok = compileall.compile_dir('my_actor', quiet=1)
assert ok, 'Compile failed'

# 2. All imports
from my_actor.config import SOURCES, DEFAULT_KEYWORDS
from my_actor.scrapers.base import BaseScraper, TrendReport
from my_actor.pipeline.noise_filter import is_noise, filter_reports
from my_actor.pipeline.interest_filter import filter_by_interests, get_interest_summary
from my_actor.pipeline.trend_score import calculate_trend_scores, get_trend_summary
from my_actor.pipeline.section_limits import group_by_source, limit_reports_per_source, MAX_TOTAL_PAGES, FIXED_PAGES
from my_actor.pdf_generator import PdfBuilder
from my_actor.main import SCRAPER_REGISTRY

assert len(SOURCES) == 15
assert len(SCRAPER_REGISTRY) == 15
assert MAX_TOTAL_PAGES == 24
assert FIXED_PAGES == 4
print(f'1..COMPILE: {len(SCRAPER_REGISTRY)} scrapers, {sum(len(v) for v in DEFAULT_KEYWORDS.values())} keywords')

# 3. Noise filter
r_ok = TrendReport(source_name='T',source_url='x',report_title='AI Report',report_url='x',raw_text='research report on trends')
r_noise = TrendReport(source_name='T',source_url='x',report_title='Press Release',report_url='x',raw_text='press release sponsored content')
assert not is_noise(r_ok)
assert is_noise(r_noise)
print('2..NOISE: ok')

# 4. Interest filter (word boundary)
r1 = TrendReport(source_name='DNI',source_url='x',report_title='AI Trends',report_url='x',raw_text='AI agents and generative AI',trend_score=0.9)
r2 = TrendReport(source_name='UNESCO',source_url='x',report_title='Sustainability',report_url='x',raw_text='ESG circular',trend_score=0.7)
f = filter_by_interests([r1,r2], ['AI agents','generative'])
assert len(f)==1 and f[0].report_title=='AI Trends', f'Interest filter fail: {[r.report_title for r in f]}'
f2 = filter_by_interests([r1,r2], [])
assert len(f2)==2
print('3..INTEREST_FILTER: word boundary ok')

# 5. Trend score
scored = calculate_trend_scores([r1,r2])
hot = [r for r in scored if 'hot_trend' in r.trend_tags]
s = get_trend_summary(scored)
assert s['total_reports']==2
print(f'4..TREND_SCORE: {s["hot_trends"]} hot, {s["emerging"]} emerging')

# 6. Section limits
reports = [TrendReport(source_name=f'S{i%5}',source_url='x',report_title=f'R{i}',report_url='x',trend_score=1.0-i*0.01) for i in range(30)]
limited = limit_reports_per_source(reports)
assert len(limited) <= 20, f'Page cap fail: {len(limited)}'
print(f'5..PAGE_CAP: 24pg budget, {len(limited)}/{len(reports)} kept')

# 7. PDF generation
builder = PdfBuilder(scored, language='pt')
pdf = builder.build()
assert len(pdf) > 5000
assert pdf[:4] == b'%PDF'
print(f'6..PDF: {len(pdf)} bytes valid')

# 8. Schema validation (if apify cli available)
import subprocess
r = subprocess.run(['apify','validate-schema'], capture_output=True, text=True)
if r.returncode==0:
    print('7..SCHEMA: valid')
else:
    # Check via apify CLI path
    r2 = subprocess.run([os.path.expanduser('~/.npm-global/bin/apify'),'validate-schema'], capture_output=True, text=True)
    ok = 'Success: Input schema is valid' in r2.stdout and 'Success: Dataset schema is valid' in r2.stdout
    assert ok, f'Schema fail: {r2.stdout}'
    print('7..SCHEMA: valid')

print('\nALL VERIFIED')
