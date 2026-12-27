(function() {
    if (window.__leagueGroupLoaded) return;
    window.__leagueGroupLoaded = true;

    const origLoadMatches = window.loadMatches;
    if (typeof origLoadMatches !== "function") {
        console.warn("[league_group] loadMatches not found");
        return;
    }

    window.loadMatches = async function() {
        await origLoadMatches.apply(this, arguments);
        try { await regroup(); } catch (e) { console.error("[league_group]", e); }
    };

    async function regroup() {
        const box = document.querySelector("#match-list");
        if (!box) return;
        const cards = Array.from(box.querySelectorAll(".match-card"));
        if (cards.length === 0) return;

        let data = [];
        try { data = await api("/api/matches"); } catch (e) {}
        const byId = new Map();
        data.forEach(m => byId.set(String(m.id), m));

        const groups = new Map();
        cards.forEach(card => {
            const id = card.getAttribute("data-id");
            const m = byId.get(id) || {};
            const league = m.league || "Другие";
            const isTop = !!m.is_top;
            if (!groups.has(league)) groups.set(league, { isTop, cards: [] });
            groups.get(league).cards.push(card);
        });

        const sorted = Array.from(groups.entries()).sort((a, b) => {
            if (a[1].isTop !== b[1].isTop) return a[1].isTop ? -1 : 1;
            return a[0].localeCompare(b[0]);
        });

        const frag = document.createDocumentFragment();
        sorted.forEach(([league, g]) => {
            const header = document.createElement("div");
            header.className = "league-header" + (g.isTop ? " league-header-top" : "");
            header.textContent = league;
            frag.appendChild(header);
            g.cards.forEach(c => {
                const lgEl = c.querySelector(".match-league");
                if (lgEl) lgEl.style.display = "none";
                frag.appendChild(c);
            });
        });

        box.innerHTML = "";
        box.appendChild(frag);
    }
})();
