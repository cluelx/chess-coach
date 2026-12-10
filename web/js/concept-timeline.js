/* All replay surfaces consume the same interval/validation records. */
(function () {
  const nature = {static: "静态", dynamic: "动态", mixed: "混合"};
  function marks(concepts, names) {
    const result = {};
    const add = (ply, item) => (result[ply] ||= []).push(item);
    for (const concept of concepts || []) {
      if (names && !names.includes(concept.text)) continue;
      for (const interval of concept.intervals || []) {
        if (!interval.displayable) continue;
        const validation = interval.validation;
        for (let ply = interval.start_ply; ply <= interval.end_ply; ply++) {
          const onset = ply === interval.start_ply;
          const event = onset ? (ply === 0 ? "原局面已有" : interval.onset === "reappeared" ? "重新出现" : "出现") : "继续存在";
          const state = onset ? "appeared" : "continued";
          add(ply, {text: concept.text, state, label: concept.text + "（" + event + "）"});
        }
        if (!interval.observed_to_end) add(interval.end_ply + 1,
          {text: concept.text, state: "disappeared", label: concept.text + "（检测已消失；不等于优势转化）"});
        const verified = validation.verified_at_ply;
        if (verified != null) add(verified, {text: concept.text, state: "verified",
          label: concept.text + "（本条变化验证完成；不代表所有应手）"});
        else add(interval.start_ply, {text: concept.text, state: "unverified",
          label: concept.text + "（即时检测，未作战术证明）"});
      }
    }
    return result;
  }
  function decorate(button, items) {
    if (!items?.length) return;
    const state = items.some(i => i.state === "appeared") ? "appeared" : items[0].state;
    button.classList.add("concept-" + state);
    button.title = items.map(i => i.label).join("；");
  }
  window.ConceptTimeline = {marks, decorate, nature};
})();
