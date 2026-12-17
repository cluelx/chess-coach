/* Shared board presentation. Chess.js remains the only source of move legality. */
(function () {
  const FILES = ["a", "b", "c", "d", "e", "f", "g", "h"];
  const PIECES = {
    p: "P", n: "N", b: "B", r: "R", q: "Q", k: "K",
  };

  const NAMES = {p:"兵",n:"马",b:"象",r:"车",q:"后",k:"王"};
  const classic = "/static/vendor/pieces/";
  const studio = "/static/academy/pieces/";
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  class Board {
    constructor(el, opts = {}) {
      this.el = el;
      this.orientation = opts.orientation || "white";
      this.interactive = !!opts.interactive;
      this.onMove = opts.onMove || null;
      this.usePreferredPieces = !opts.pieceBase || opts.pieceBase === classic;
      this.pieceBase = this.usePreferredPieces ? Board.pieceBase() : opts.pieceBase;
      this.focusIndex = 52;
      this.lastLayout = "";
      this.pieceKeys = [];
      this.moving = [];
      this.chess = new Chess(opts.fen || undefined);
      this.selected = null;
      this.lastMove = null;
      this.arrow = null;
      this.arrows = [];
      this.marks = [];
      this.hints = [];
      this.el.classList.add("board-wrap");

      const inner = document.createElement("div");
      inner.className = "board";
      this.inner = inner;
      this.el.innerHTML = "";
      this.el.appendChild(inner);

      this.arrowSvg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      this.arrowSvg.setAttribute("class", "arrow-layer");
      this.arrowSvg.setAttribute("viewBox", "0 0 100 100");
      this.arrowSvg.setAttribute("preserveAspectRatio", "none");
      inner.appendChild(this.arrowSvg);

      this.arrowSvg.setAttribute("aria-hidden", "true");
      this.inner.setAttribute("role", "group");
      this._build();
      this._bindInput();
      this.render();
    }

    static pieceBase() {
      return window.Academy?.prefs.pieces === "atelier" ? studio : classic;
    }

    _build() {
      this.squares = [];
      for (let row = 0; row < 8; row++) {
        for (let col = 0; col < 8; col++) {
          const sq = document.createElement("div");
          sq.className = "sq";
          sq.dataset.row = row;
          sq.dataset.col = col;
          this.inner.appendChild(sq);
          this.squares.push(sq);
        }
      }
    }

    _bindInput() {
      const area=this.inner;
      // One per-board delegate, not 64 retained closures. Legacy overlays that
      // provide an explicit square click handler still own that interaction.
      area.addEventListener("click",event=>{
        const sq=event.target.closest(".sq");
        if(!sq||sq.parentElement!==area||sq.onclick||event.defaultPrevented||this.promo)return;
        if(this.inspectSquare)this.inspectSquare(sq.dataset.sq);
        else this._click(sq.dataset.sq);
      });
      area.addEventListener("keydown", event => {
        if ((!this.interactive&&!this.inspectSquare) || this.promo) return;
        const sq = event.target.closest(".sq");
        if (!sq) return;
        let index = Number(sq.dataset.row) * 8 + Number(sq.dataset.col);
        const step = {ArrowUp:-8,ArrowDown:8,ArrowLeft:-1,ArrowRight:1};
        if (event.key in step) {
          const next = index + step[event.key];
          if (next >= 0 && next < 64 && (Math.abs(step[event.key])===8 || next >> 3 === index >> 3)) {
            this.focusIndex=next;sq.tabIndex=-1;
            this.squares[next].tabIndex=0;this.squares[next].focus({preventScroll:true});
          }
        } else if (["Enter"," "].includes(event.key)) sq.click();
        else if (event.key==="Escape" && this.selected) this._click(this.selected);
        else return;
        event.preventDefault();event.stopPropagation();
      });
      area.addEventListener("focusin", event => {
        const i=this.squares.indexOf(event.target);
        if(i<0||(!this.interactive&&!this.inspectSquare))return;
        this.squares[this.focusIndex].tabIndex=-1;
        this.focusIndex=i;event.target.tabIndex=0;
      });
      area.addEventListener("pointerdown", e => {
        if (!this.interactive || this.inspectSquare || this.promo || e.button!==0 || !e.isPrimary) return;
        const sq = e.target.closest(".sq");
        const id=sq?.dataset.sq;
        if(!id || this.chess.get(id)?.color!==this.turn) return;
        this._cancelDrag?.();
        const initial={x:e.clientX,y:e.clientY};
        const events=new AbortController();
        let sprite=null, target=null;
        const move=event=>{
          if(event.pointerId!==e.pointerId) return;
          const dx=event.clientX-initial.x,dy=event.clientY-initial.y;
          if(!sprite && dx*dx+dy*dy<25)return;
          if(!sprite){
            if(!this.interactive || !area.isConnected || !sq.querySelector("img"))return cancel();
            this._select(id);
            sprite=sq.querySelector("img");
            sprite.classList.add("piece-lifted");
            area.classList.add("dragging");
            if(area.hasPointerCapture(e.pointerId)===false && event.buttons) area.setPointerCapture(e.pointerId);
          }
          sprite.style.transform="translate("+dx+"px,"+dy+"px)";
          target?.classList.remove("drag-target");
          target=document.elementFromPoint(event.clientX,event.clientY)?.closest(".sq");
          if(!area.contains(target))target=null;
          target?.classList.add("drag-target");
        };
        const cancel=()=>{
          events.abort();
          if(sprite){sprite.style.transform="";sprite.classList.remove("piece-lifted")}
          target?.classList.remove("drag-target");
          area.classList.remove("dragging");
          this._cancelDrag=null;
        };
        const drop=event=>{
          if(event.pointerId!==e.pointerId)return;
          const dest=target?.dataset.sq;
          cancel();
          if(!sprite)return;
          this.blockClick=true;
          setTimeout(()=>{this.blockClick=false},0);
          if(this.interactive&&dest&&dest!==id){this.skipMotion=true;this._click(dest);this.skipMotion=false;}
          else if(this.selected)this._click(this.selected);
        };
        this._cancelDrag=cancel;
        for(const [name,fn] of [["pointermove",move],["pointerup",drop],["pointercancel",cancel],["blur",cancel]])
          window.addEventListener(name,fn,{signal:events.signal});
      });
      area.addEventListener("click",e=>{if(this.blockClick){e.stopImmediatePropagation();e.preventDefault()}},true);
    }

    _sqToRC(sq) {
      const file = FILES.indexOf(sq[0]);
      const rank = parseInt(sq[1], 10) - 1;
      if (this.orientation === "white") return { row: 7 - rank, col: file };
      return { row: rank, col: 7 - file };
    }

    _rcToSq(row, col) {
      const file = this.orientation === "white" ? col : 7 - col;
      const rank = this.orientation === "white" ? 7 - row : row;
      return FILES[file] + (rank + 1);
    }

    setFen(fen, { keepLast = false } = {}) {
      this._cancelDrag?.();this.promo?.remove();this.promo=null;
      this.chess = new Chess(fen);
      if (!keepLast) this.lastMove = null;
      this.selected = null;
      this.hints = [];
      this.render();
    }

    get fen() { return this.chess.fen(); }
    get turn() { return this.chess.turn(); }

    setOrientation(o) {
      this._cancelDrag?.();
      this.orientation = o;
      this.render();
    }

    setInteractive(on) {
      if(!on)this._cancelDrag?.();
      this.interactive = !!on;
      this.selected = null;
      this.hints = [];
      this.render();
    }

    setLastMove(from, to) {
      this.lastMove = from && to ? { from, to } : null;
      this.render();
    }

    setArrow(from, to, color) {
      this.arrow = from && to ? { from, to, color } : null;
      this.arrows = this.arrow ? [this.arrow] : [];
      this._drawArrow();
    }

    /** 多条箭头同时画：实际走法用暖色，建议走法用绿色。 */
    setArrows(list) {
      this.arrow = null;
      this.arrows = (list || []).filter((a) => a && a.from && a.to);
      this._drawArrow();
    }

    /** 高亮若干格子（教学局面里标出关键格）。 */
    setMarks(list) {
      this.marks = list || [];
      this.render();
    }

    clearArrow() { this.arrow = null; this.arrows = []; this._drawArrow(); }

    _drawArrow() {
      this.arrowSvg.innerHTML = "";
      const list = this.arrows && this.arrows.length ? this.arrows : (this.arrow ? [this.arrow] : []);
      const cx = (rc) => rc.col * 12.5 + 6.25;
      const cy = (rc) => rc.row * 12.5 + 6.25;
      for (const item of list) {
        const a = this._sqToRC(item.from);
        const b = this._sqToRC(item.to);
        const x1 = cx(a), y1 = cy(a), x2 = cx(b), y2 = cy(b);
        const angle = Math.atan2(y2 - y1, x2 - x1);
        const dist = Math.hypot(x2 - x1, y2 - y1);
        if (!dist) continue;
        // Keep the tip centred on its square. Enlarge the head under a piece so
        // both wings stay visible. The shaft overlaps its base by half a unit.
        const occupied = !!this.chess.get(item.to);
        const length = Math.min(dist * .52, occupied ? 6.25 : 4.1);
        const spread = occupied ? 2.6 : 2.15;
        const ux = Math.cos(angle), uy = Math.sin(angle);
        const hx = x2 - ux * length, hy = y2 - uy * length;
        const ex = hx + .5 * ux, ey = hy + .5 * uy;
        const stroke = item.color === "red" ? "var(--actual, #ac3b25)" : "var(--best, #126240)";
        const fill = stroke;
        const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
        line.setAttribute("x1", x1); line.setAttribute("y1", y1);
        line.setAttribute("x2", ex); line.setAttribute("y2", ey);
        line.setAttribute("stroke", stroke);
        line.setAttribute("stroke-width", "1.6");
        line.setAttribute("stroke-linecap", "round");
        this.arrowSvg.appendChild(line);
        const head = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
        const p1 = [x2, y2];
        const p2 = [hx + uy * spread, hy - ux * spread];
        const p3 = [hx - uy * spread, hy + ux * spread];
        head.setAttribute("points", [p1, p2, p3].map((p) => p.join(",")).join(" "));
        head.setAttribute("fill", fill);
        this.arrowSvg.appendChild(head);
      }
    }

    render() {
      if(this.usePreferredPieces && this.pieceBase!==Board.pieceBase()){
        this.pieceBase=Board.pieceBase();
        this.pieceKeys=[];
      }
      const boardArr = this.chess.board();
      const layout = this.chess.fen().split(" ")[0];
      const sameSide=this.lastSide===this.orientation;
      const update=this.lastLayout!==layout || !sameSide;
      const actionable=this.interactive||!!this.inspectSquare;
      this.inner.classList.toggle("can-move", this.interactive && !this.inspectSquare);
      this.inner.classList.toggle("can-inspect", !!this.inspectSquare);
      const arrival=[],departures=[];
      if(update){
        this.moving.forEach(x=>x.cancel());this.moving=[];
      }
      const turn = this.chess.turn();
      const kingSq = this._kingInCheckSquare(turn);
      this.inner.setAttribute("aria-label",(turn==="w"?"白方":"黑方")+"走棋"+(kingSq?"，被将军":"")+
        (this.inspectSquare?"。方向键移动，回车查看格子证据":this.interactive?"。方向键移动，回车选择或落子":"。预览棋盘"));
      for (let row = 0; row < 8; row++) {
        for (let col = 0; col < 8; col++) {
          const el = this.squares[row * 8 + col];
          const sqName = this._rcToSq(row, col);
          const isLight = (row + col) % 2 === 0;
          el.className = "sq " + (isLight ? "light" : "dark");
          el.dataset.sq = sqName;
          const idx=row*8+col;
          const piece=boardArr[this.orientation==="white"?row:7-row][this.orientation==="white"?col:7-col];
          const key=piece ? piece.color+PIECES[piece.type] : "";
          if(this.pieceKeys[idx]!==key || !sameSide) {
            const old=this.pieceKeys[idx];
            if(old)departures.push({key:old,row,col});
            el.replaceChildren();
            if(key) {
              const img=document.createElement("img");
              img.src=typeof this.pieceBase==="function"?this.pieceBase(key):this.pieceBase+key+".svg";
              img.alt=""; img.draggable=false;
              el.append(img);arrival.push({key,row,col,img});
            }
            this.pieceKeys[idx]=key;
          }
          el.tabIndex=actionable && this.focusIndex===idx?0:-1;
          el.setAttribute("role",actionable?"button":"img");
          const status=[sqName,piece ? (piece.color==="w"?"白":"黑")+NAMES[piece.type]:"空格"];
          if(this.hints.includes(sqName))status.push(piece?"可吃子":"可落子");
          if(sqName===kingSq)status.push("将军");
          el.setAttribute("aria-label",status.join("，"));
          if (this.lastMove && (this.lastMove.from === sqName || this.lastMove.to === sqName)) {
            el.classList.add("last");
          }
          if (this.selected === sqName) el.classList.add("sel");
          if(this.interactive&&!this.inspectSquare)el.setAttribute("aria-pressed",String(this.selected===sqName));
          else el.removeAttribute("aria-pressed");
          if (this.hints.includes(sqName)) {
            el.classList.add("hint");
            if (this.chess.get(sqName)) el.classList.add("cap");
          }
          if (kingSq === sqName) el.classList.add("check");
          if (this.marks && this.marks.includes(sqName)) el.classList.add("mark");

          // 坐标
          const showFile=row===7&&!el.querySelector(".coord.f");
          const showRank=col===0&&!el.querySelector(".coord.r");
          if (showFile) {
            const s = document.createElement("span");
            s.className = "coord f";
            s.textContent = sqName[0];
            el.appendChild(s);
          }
          if (showRank) {
            const s = document.createElement("span");
            s.className = "coord r";
            s.textContent = sqName[1];
            el.appendChild(s);
          }


        }
      }
      if(update && sameSide && !this.skipMotion && !reduce.matches && arrival.length<=2 && departures.length<=3){
        for(const next of arrival){
          const prev=departures.find(x=>x.key===next.key);
          if(!prev)continue;
          const dx=(prev.col-next.col)*100/.93,dy=(prev.row-next.row)*100/.93;
          this.moving.push(next.img.animate([{transform:"translate("+dx+"%,"+dy+"%)"},{transform:"translate(0,0)"}],
            {duration:155,easing:"cubic-bezier(.22,.7,.3,1)"}));
        }
      }
      this.lastLayout=layout;this.lastSide=this.orientation;
      this._drawArrow();
    }

    _kingInCheckSquare(color) {
      if (!this.chess.in_check()) return null;
      const rows = this.chess.board();
      for (const r of rows) {
        for (const cell of r) {
          if (cell && cell.type === "k" && cell.color === color) {
            return cell.square;
          }
        }
      }
      return null;
    }

    _click(sqName) {
      if (!this.interactive) return;
      const mover = this.chess.turn();
      const piece = this.chess.get(sqName);
      if (this.selected) {
        if (sqName === this.selected) {
          this.selected = null; this.hints = []; this.render(); return;
        }
        const moved = this._tryMove(this.selected, sqName);
        if (moved) return;
        if (piece && piece.color === mover) {
          this._select(sqName);
          return;
        }
        this.selected = null; this.hints = []; this.render();
        return;
      }
      if (piece && piece.color === mover) this._select(sqName);
    }

    _select(sqName) {
      this.selected = sqName;
      const moves = this.chess.moves({ square: sqName, verbose: true });
      this.hints = moves.map((m) => m.to);
      this.render();
    }

    _tryMove(from, to) {
      const moves = this.chess.moves({ square: from, verbose: true }).filter((m) => m.to === to);
      if (!moves.length) return false;
      const needsPromo = moves.some((m) => m.promotion);
      if (needsPromo) {
        this._askPromotion(from, to);
        return true;
      }
      const mv = this.chess.move({ from, to });
      this.selected = null; this.hints = [];
      this.lastMove = { from, to };
      this.render();
      if (this.onMove) this.onMove(mv, from, to);
      return true;
    }

    _askPromotion(from, to) {
      const color = this.chess.turn() === "w" ? "w" : "b";
      const overlay = document.createElement("div");
      if(this.promo)return;
      this.promo=overlay;
      overlay.className = "promo";
      overlay.setAttribute("role","dialog");overlay.setAttribute("aria-modal","true");overlay.setAttribute("aria-label","请选择升变棋子");
      const close=()=>{
        this.promo=null;overlay.remove();
        this.squares[this.focusIndex].focus({preventScroll:true});
      };
      overlay.onkeydown=e=>{
        if(e.key==="Escape"){e.stopPropagation();e.preventDefault();close();this.selected=null;this.hints=[];this.render();return}
        if(e.key!=="Tab")return;
        const all=[...overlay.children],idx=all.indexOf(document.activeElement);
        all[(idx+(e.shiftKey?-1:1)+all.length)%all.length].focus();e.preventDefault();e.stopPropagation();
      };
      ["q", "r", "b", "n"].forEach((p) => {
        const b = document.createElement("button");
        const img = document.createElement("img");
        const key=color+p.toUpperCase();
        img.src=typeof this.pieceBase==="function"?this.pieceBase(key):this.pieceBase+key+".svg";
        img.alt=NAMES[p];b.title="升变为"+NAMES[p];b.type="button";b.setAttribute("aria-label",b.title);
        b.appendChild(img);
        b.onclick = (e) => {
          e.stopPropagation();
          close();
          const mv = this.chess.move({ from, to, promotion: p });
          this.selected = null; this.hints = [];
          this.lastMove = { from, to };
          this.render();
          if (this.onMove) this.onMove(mv, from, to);
        };
        overlay.appendChild(b);
      });
      this.el.appendChild(overlay);
      overlay.firstElementChild.focus({preventScroll:true});
    }

    undo() {
      const mv = this.chess.undo();
      this.selected = null; this.hints = []; this.lastMove = null;
      this.render();
      return mv;
    }
  }

  window.Board = Board;
})();
