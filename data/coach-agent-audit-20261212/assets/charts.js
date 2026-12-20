(function () {
  var s = getComputedStyle(document.documentElement);
  var accent = s.getPropertyValue('--accent').trim();
  var accent2 = s.getPropertyValue('--accent2').trim();
  var ink = s.getPropertyValue('--ink').trim();
  var muted = s.getPropertyValue('--muted').trim();
  var rule = s.getPropertyValue('--rule').trim();
  var bg2 = s.getPropertyValue('--bg2').trim();
  var base = {
    animation: false,
    textStyle: { color: ink, fontSize: 12 },
    tooltip: { appendToBody: true, backgroundColor: '#fff', borderColor: rule, textStyle: { color: ink, fontSize: 12 } }
  };

  // 1. 单轮上下文各部分的字符/字节上限
  var c1 = echarts.init(document.getElementById('chart-context'), null, { renderer: 'svg' });
  var parts = [
    ['System Prompt（COACH_PROMPT）', 1981],
    ['28 个应用工具定义（JSON Schema）', 11041],
    ['历史对话（上限 12 条 / 18,000 字符）', 21200],
    ['当前用户消息（上限 6,000 字符）', 6000],
    ['本轮累计工具返回（预算上限）', 120000]
  ];
  c1.setOption(Object.assign({}, base, {
    grid: { left: 210, right: 70, top: 10, bottom: 30 },
    xAxis: { type: 'value', name: 'UTF-8 字节', nameTextStyle: { color: muted }, axisLabel: { color: muted }, splitLine: { lineStyle: { color: rule } } },
    yAxis: { type: 'category', data: parts.map(function (p) { return p[0]; }), axisLabel: { color: ink, fontSize: 11 }, axisLine: { lineStyle: { color: rule } } },
    series: [{
      type: 'bar', data: parts.map(function (p) { return p[1]; }),
      barWidth: '55%',
      itemStyle: { color: function (p) { return p.dataIndex >= 2 ? accent2 : accent; } },
      label: { show: true, position: 'right', color: ink, formatter: function (p) { return p.value.toLocaleString(); } }
    }]
  }));
  window.addEventListener('resize', function () { c1.resize(); });

  // 2. 预算停止原因真实分布
  var c2 = echarts.init(document.getElementById('chart-stop'), null, { renderer: 'svg' });
  c2.setOption(Object.assign({}, base, {
    grid: { left: 120, right: 40, top: 20, bottom: 30 },
    xAxis: { type: 'value', minInterval: 1, axisLabel: { color: muted }, splitLine: { lineStyle: { color: rule } } },
    yAxis: { type: 'category', data: ['tool_limit', 'result_size_limit', 'empty_limit', 'time_limit', 'sdk_turn_limit'], axisLabel: { color: ink }, axisLine: { lineStyle: { color: rule } } },
    series: [{
      type: 'bar', data: [2, 1, 1, 0, 0], barWidth: '50%',
      itemStyle: { color: function (p) { return p.value > 0 ? accent : rule; } },
      label: { show: true, position: 'right', color: ink, formatter: '{c} 次' }
    }]
  }));
  window.addEventListener('resize', function () { c2.resize(); });

  // 3. 检索命中率：现状排序 vs BM25 反事实
  var c3 = echarts.init(document.getElementById('chart-hit'), null, { renderer: 'svg' });
  c3.setOption(Object.assign({}, base, {
    legend: { data: ['现状（ORDER BY d.id）', 'BM25 反事实基线'], textStyle: { color: muted }, top: 0 },
    grid: { left: 50, right: 30, top: 45, bottom: 40 },
    xAxis: { type: 'category', data: ['英文精确标题\nn=14', '英文短标题\nn=14', '中文口语化\nn=5', '主题码精确\nn=8'], axisLabel: { color: muted, fontSize: 11 }, axisLine: { lineStyle: { color: rule } } },
    yAxis: { type: 'value', max: 1, name: 'Hit@5', nameTextStyle: { color: muted }, axisLabel: { color: muted }, splitLine: { lineStyle: { color: rule } } },
    series: [
      { name: '现状（ORDER BY d.id）', type: 'bar', data: [0.4286, 0.4286, 0.0, 1.0], itemStyle: { color: accent2 }, label: { show: true, position: 'top', color: ink, formatter: function (p) { return (p.value * 100).toFixed(1) + '%'; } } },
      { name: 'BM25 反事实基线', type: 'bar', data: [0.7143, 0.9286, 0.0, 1.0], itemStyle: { color: accent + '99' }, label: { show: true, position: 'top', color: muted, formatter: function (p) { return (p.value * 100).toFixed(1) + '%'; } } }
    ]
  }));
  window.addEventListener('resize', function () { c3.resize(); });

  // 4. 单条回答的资源卡片数量
  var c4 = echarts.init(document.getElementById('chart-res'), null, { renderer: 'svg' });
  var runs = ['e5fb2bd2', '57f3fbf3', '115367f5', '0f7788f7', '791b0b77', 'ef4de382', 'd75803f4'];
  var vals = [27, 28, 32, 39, 46, 51, 68];
  c4.setOption(Object.assign({}, base, {
    grid: { left: 55, right: 30, top: 20, bottom: 50 },
    xAxis: { type: 'category', data: runs, axisLabel: { color: muted, fontSize: 10, rotate: 30 }, axisLine: { lineStyle: { color: rule } } },
    yAxis: { type: 'value', name: '资源数/次', nameTextStyle: { color: muted }, axisLabel: { color: muted }, splitLine: { lineStyle: { color: rule } } },
    series: [{
      type: 'bar', data: vals, barWidth: '55%',
      itemStyle: { color: function (p) { return p.value >= 50 ? accent2 : accent; } },
      label: { show: true, position: 'top', color: ink },
      markLine: { silent: true, symbol: 'none', lineStyle: { color: muted, type: 'dashed' }, data: [{ yAxis: 39, label: { formatter: '中位 39', color: muted } }] }
    }]
  }));
  window.addEventListener('resize', function () { c4.resize(); });

  // 5. 知识库构成
  var c5 = echarts.init(document.getElementById('chart-kb'), null, { renderer: 'svg' });
  c5.setOption(Object.assign({}, base, {
    legend: { bottom: 0, textStyle: { color: muted, fontSize: 11 } },
    series: [{
      type: 'pie', radius: ['42%', '68%'], center: ['50%', '44%'],
      itemStyle: { borderColor: '#fff', borderWidth: 2 },
      label: { color: ink, fontSize: 11, formatter: '{b}\n{c}' },
      data: [
        { name: 'qa 问答（正文 2,285 万字符）', value: 26528, itemStyle: { color: accent } },
        { name: 'praxis 引擎证据（无正文摘要）', value: 9016, itemStyle: { color: accent2 } },
        { name: 'article 但正文为空', value: 168, itemStyle: { color: muted } },
        { name: 'book / annotated_game 正文为空', value: 7, itemStyle: { color: rule } }
      ]
    }]
  }));
  window.addEventListener('resize', function () { c5.resize(); });
})();
