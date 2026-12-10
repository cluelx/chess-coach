window.DEMO = {
  pgn: '[Event "Opera Game · 教学样例"]\n[White "Paul Morphy"]\n[Black "Duke & Count"]\n[Result "1-0"]\n\n1. e4 e5 2. Nf3 d6 3. d4 Bg4 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 7. Qb3 Qe7 8. Nc3 c6 9. Bg5 b5 10. Nxb5 cxb5 11. Bxb5+ Nbd7 12. O-O-O Rd8 13. Rxd7 Rxd7 14. Rd1 Qe6 15. Bxd7+ Nxd7 16. Qb8+ Nxb8 17. Rd8# 1-0',
  title: 'Morphy vs Duke & Count',
  lessons: [
    {ply:6, label:'03… Bg4', title:'先出子，再施压', theme:'出子效率', best:'Nf6', actual:'Bg4', prompt:'中心已经接触。黑方怎样兼顾出子与王的安全？', hint:'看看还留在底线的王翼马。', why:'实战 Bg4 牵制白马，但白方可以 dxe5 打开中心。Nf6 先发展王翼马，让黑王更接近易位。', actualLine:['Bg4','dxe5','Bxf3','Qxf3'], bestLine:['Nf6','Nc3','Nbd7'], before:0.3,after:0.9},
    {ply:16, label:'08… c6', title:'别让发展停下来', theme:'发展与防守', best:'Nc6', actual:'c6', prompt:'白后和白象共同瞄准 f7。你会怎样增加防守力量？', hint:'发展后翼马，同时给中心增加控制。', why:'c6 花了一步兵棋，b8 马仍未出动。对比 Nc6，黑方能更快连接子力；白方的 f7 压力仍需持续留意。', actualLine:['c6','Bg5','b5'], bestLine:['Nc6','Bg5','Nd4'], before:1.1,after:1.8},
    {ply:18, label:'09… b5', title:'进攻之前，检查牵制', theme:'王的安全', best:'Nbd7', actual:'b5', prompt:'你的王还在中央。赶走白象之前，先检查哪一枚子不能自由移动？', hint:'f6 马被 g5 象牵制。试着让 b8 马参与防守。', why:'b5 看似赶象，却给了白方 Nxb5 打开线路的机会。f6 马受到 g5 象对皇后的牵制。Nbd7 是本样例的防守候选：先发展后翼马，增加 f6 的防守力量。', actualLine:['b5','Nxb5','cxb5','Bxb5+'], bestLine:['Nbd7','O-O-O','Rd8'], before:1.8,after:3.2}
  ],
  // Deliberately illustrative, not a Stockfish run. Positive = white advantage.
  evals:[0,.2,0,.2,.3,.3,.9,.9,1,1,1.1,1.2,1.1,1.3,1.2,1.1,1.8,1.8,3.2,3.2,3.5,3.5,3.7,4,4.2,4.5,4.8,5,5.5,6,6.4,7,7.5,8]
};
