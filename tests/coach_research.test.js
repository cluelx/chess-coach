const assert=require('node:assert/strict');
require('../web/js/coach-research.js');
const {preview}=globalThis.CoachResearch;
for(const q of ['什么是孤兵？','介绍一下斯堪的纳维亚防御','我执黑最常用的开局是什么？','解释这篇文章的第三段','Stockfish 认为这里应该怎么走？'])assert.equal(preview(q),null,q);
assert.equal(preview('分析我最近输掉的棋局').fields.length,1);
assert.equal(preview('分析最近30盘败局').fields.length,0);
assert.equal(preview('我想系统学习西西里防御').fields.length,1);
assert.equal(preview('我想执黑系统学习斯堪的纳维亚防御').fields.length,0);
assert.equal(preview('帮我找一些 B 站伦敦体系的视频').fields.length,0);
assert.equal(preview('找视频，不联网').scope,'local');
assert.equal(preview('找教程','local').steps.some(x=>x.includes('联网')),false);

assert.equal(preview('找出过去类似局面').scope,'mixed');
assert.equal(preview('只用本地找出过去类似局面').scope,'local');
assert.ok(preview('帮我找一些 B 站讲解伦敦体系的视频').steps.includes('查找已有 B 站教程'));
