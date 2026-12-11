/* A verdict given: on advice, a design, what was built, a need or a proposed rule. A disagreement, another try, a
   rejection or a send-back asks why; an approval with a remark asks for the remark. On the Review tab the page moves on
   to the next open item; the top bar says what the verdict did. */
(() => {
  const ux = window.UX;
  const QUESTIONS = { disagree: "Why?", reject: "Why?", redo: "What should the team do differently?", "send-back": "What is not good?" };

  function reasonFor(remark, verdict) {
    if (remark) return ux.ask("Your remark with the approval", "It goes into the backlog item, before the changes: the builder reads it first.");
    return QUESTIONS[verdict] ? ux.ask(QUESTIONS[verdict], "The team reads this next time.") : "";
  }

  const moved = (out, verdict) => `${out.pbi} moved to ${verdict === "accept" ? "review" : "doing"}${out.finding ? `, ${out.finding} written` : ""}`;
  const SAID = [
    [out => out.rule, out => `Rule ${out.rule} written: it holds from the next round`],
    [out => out.moved, moved],
    [out => out.not_moved, out => out.not_moved],
    [out => out.walk, out => `Design requested: ${out.walk}${out.queued ? " (waits in the queue)" : ""}`],
    [out => out.pbi, out => `Approved: ${out.pbi} is on the board`],
    [out => out.started, () => "The next design has started"],
    [out => out.queued, () => "The next design waits in the queue"],
  ];
  const said = (out, verdict) => { const hit = SAID.find(([when]) => when(out)); return hit ? hit[1](out, verdict) : "Saved"; };

  ux.verdict = async v => {
    const remark = v.dataset.verdict === "approve-remark";  // an approval with the product owner's words for the builder
    const verdict = remark ? "approve" : v.dataset.verdict;
    const reason = await reasonFor(remark, verdict);
    if (reason === null || (remark && !reason.trim())) return;
    if (ux.tab === "review") ux.review.onToNext();
    try {
      const out = await ux.api("api/verdict", { id: v.dataset.id, verdict, reason });
      ux.tell(said(out, verdict));
    } catch (err) { ux.tell(err.message); }
    return ux.load();
  };
})();
