(function() {
    if (window.__leagueGroupLoaded) return;
    window.__leagueGroupLoaded = true;

    const origLoadMatches = window.loadMatches;
    if (typeof origLoadMatches !== "function") {
        console.warn("[league_group] loadMatches not found");
        return;
    }

    const moBox = document.querySelector("#match-list");
    if (moBox) {
        let busy = false;
        const runRegroup = () => {
            if (busy) return;
            const cards = moBox.querySelectorAll(".match-card");
            const headers = moBox.querySelectorAll(".league-header");
            if (cards.length > 0 && headers.length === 0) {
                busy = true;
                Promise.resolve(regroup())
                    .catch(e => console.error("[league_group]", e))
                    .finally(() => { busy = false; });
            }
        };
        const mo = new MutationObserver(runRegroup);
        mo.observe(moBox, { childList: true });
        runRegroup();
    }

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
            const tier = m.tier ?? 99;
            if (!groups.has(league)) groups.set(league, { tier, cards: [] });
            else groups.get(league).tier = Math.min(groups.get(league).tier, tier);
            groups.get(league).cards.push(card);
        });

        const sorted = Array.from(groups.entries()).sort((a, b) => {
            if (a[1].tier !== b[1].tier) return a[1].tier - b[1].tier;
            return a[0].localeCompare(b[0]);
        });

        const frag = document.createDocumentFragment();
        sorted.forEach(([league, g]) => {
            const header = document.createElement("div");
            header.className = "league-header tier-" + g.tier;
            const flag = (typeof window.getLeagueFlag === "function") ? window.getLeagueFlag(league) : "";
            if (flag && flag !== "⚽") {
                const flagSpan = document.createElement("span");
                flagSpan.className = "league-flag";
                flagSpan.style.cssText = "margin-right:6px;";
                flagSpan.textContent = flag;
                header.appendChild(flagSpan);
            }
            const nameSpan = document.createElement("span");
            nameSpan.textContent = league;
            header.appendChild(nameSpan);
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
