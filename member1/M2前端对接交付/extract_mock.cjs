// 读取实际模块Mock初始化结果；不启动页面、不访问网络或数据库。
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const crypto = require('node:crypto');
const root = path.resolve(__dirname, '../..');
const publicMock = fs.readFileSync(path.join(root, 'frontend/assets/js/mock.js'), 'utf8');
const moduleSource = fs.readFileSync(path.join(root, 'frontend/assets/js/m2-orders.js'), 'utf8');
const marker = '  const syncTabs = () =>';
if (!moduleSource.includes(marker)) throw new Error('模块初始化结构已变化，需重新审查提取位置');
const context = {};
context.window = context;
vm.createContext(context);
vm.runInContext(publicMock, context);
const contractFile = path.join(root, 'frontend/assets/js/m2-contract.js');
if (fs.existsSync(contractFile)) vm.runInContext(fs.readFileSync(contractFile, 'utf8'), context);
vm.runInContext(moduleSource.replace(marker, '  globalThis.handoffOrders = orders;\n' + marker), context);
const result = {
  note: '从现有M2模块实际初始化提取的合成Mock；不是数据库数据，也不是已冻结HTTP响应',
  source_file: 'frontend/assets/js/m2-orders.js',
  source_sha256: crypto.createHash('sha256').update(moduleSource).digest('hex'),
  total: context.handoffOrders.length,
  items: context.handoffOrders
};
fs.writeFileSync(path.join(__dirname, 'current-ui-orders.mock.json'), JSON.stringify(result, null, 2) + '\n');
console.log(`提取${result.total}条实际页面Mock；网络/数据库访问0次。`);
