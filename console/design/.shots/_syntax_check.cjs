/* 临时脚本：把原型 HTML 里的内联 <script> 块抽出来做语法检查（用完即删） */
const fs = require('fs');
const vm = require('vm');
const file = process.argv[2];
const html = fs.readFileSync(file, 'utf8');
const re = /<script[^>]*>([\s\S]*?)<\/script>/g;
let m;
let i = 0;
while ((m = re.exec(html)) !== null) {
  i += 1;
  const code = m[1];
  const lines = code.split('\n');
  try {
    new vm.Script(code, { filename: 'block' + i + '.js' });
    console.log('block ' + i + ': OK (' + lines.length + ' lines)');
  } catch (e) {
    console.log('block ' + i + ': SYNTAX ERROR -> ' + e.message);
    const st = String(e.stack || '').split('\n').slice(0, 6).join('\n');
    console.log(st);
    const mm = String(e.stack || '').match(/block\d+\.js:(\d+)/);
    if (mm) {
      const line = Number(mm[1]);
      console.log('--- around line ' + line + ' ---');
      console.log(lines.slice(Math.max(0, line - 5), line + 4)
        .map((l, k) => (Math.max(0, line - 5) + k + 1) + ': ' + l).join('\n'));
    }
  }
}
