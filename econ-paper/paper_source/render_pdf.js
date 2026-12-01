// Renders paper.html to PDF with page numbers: node render_pdf.js in.html out.pdf
const { chromium } = require('playwright');

(async () => {
  const [src, out] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto('file://' + src, { waitUntil: 'networkidle' });
  await page.pdf({
    path: out,
    format: 'Letter',
    margin: { top: '1in', bottom: '0.9in', left: '1in', right: '1in' },
    printBackground: true,
    displayHeaderFooter: true,
    headerTemplate: '<span></span>',
    footerTemplate: '<div style="width:100%;text-align:center;font-family:Liberation Serif,serif;font-size:10px;"><span class="pageNumber"></span></div>',
  });
  await browser.close();
})();
