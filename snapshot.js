// Court Vision – READ-ONLY Sport5 snapshot. Run in the built-in browser on https://fantasyeuroleague.sport5.co.il
// (logged-in tab). Reads the national top 100 + TP23/TP8, and the friends league (set FRIENDS_LEAGUE_ID) squads, then posts the
// result as text (the browser can't post to localhost from Sport5): save it with
//   data/national/top100_round<after>.txt and friends_round<after>.txt. Never changes anything in the Sport5 account.
// Usage: run it, then read window.__cvSnap.top100 / .friends (in chunks of ~6000 chars if needed).
(async () => {
  const B = 'https://dreamteam.sport5.co.il/api/';
  const x = u => new Promise(res => { const r = new XMLHttpRequest(); r.open('GET', B + u); r.withCredentials = true; r.onload = () => { try { res(JSON.parse(r.responseText)); } catch (e) { res(null); } }; r.onerror = () => res(null); r.send(); });
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const lg = await x('Leagues/Get?seasonId=11'); const after = lg.data.roundIndex;  // roundIndex = rounds already scored
  const line = async (u, pos, tot, rs) => {
    const d = await x('UserTeam/GetUserAndTeam?seasonId=11&userId=' + u); const ut = d && d.data && d.data.userTeam;
    if (!ut) return `${u}|${pos}|${tot}|ERR`;
    const ids = ut.userTeamPlayers.filter(p => !p.isRemoved).map(p => p.playerId + (p.isReserve ? 'r' : '')).join(',');
    const bon = (ut.bonusesData || []).map(b => b.bonusId + '@' + b.usageRoundId).join(';');
    await wait(90); return `${u}|${pos}|${tot}|${rs}|${ut.captainId}|${ut.subCaptainId}|${bon}|${ids}|${ut.roundId}`;
  };
  const head = `# user_id|pos|total|round_pts|captain|vice|bonusId@roundId;...|player_ids (r=bench)|team_roundId — read ${new Date().toISOString()}, after round ${after}\n`;
  // national top 100 + my two teams
  let teams = [];
  for (let p = 0; teams.length < 100 && p < 10; p++) { const d = await x(`CustomLeagues/GetLeagueData?seasonId=11&leagueId=null&teamId=null&isPerRound=false&pageIndex=${p}&searchText=`); if (!d || !d.data.teams.length) break; teams = teams.concat(d.data.teams); }
  const mine = [];
  for (const n of ['TP23', 'TP8']) { const d = await x(`CustomLeagues/GetLeagueData?seasonId=11&leagueId=null&teamId=null&isPerRound=false&pageIndex=0&searchText=${n}`); const t = d && d.data.teams.find(t => t.name === n); if (t) mine.push(t); }
  let out = head;
  for (const t of [...teams.slice(0, 100), ...mine]) out += await line(t.userId, t.position + 1, t.totalScore, t.roundScore) + '\n';
  const r1 = out;
  // friends league
  const fl = await x('CustomLeagues/GetLeagueData?seasonId=11&leagueId=FRIENDS_LEAGUE_ID&teamId=null&isPerRound=false&pageIndex=0&searchText=');
  let out2 = head;
  for (const t of (fl && fl.data.teams) || []) out2 += (await line(t.userId, t.position + 1, t.totalScore, t.roundScore)) + `|${t.name}\n`;
  const r2 = out2;
  window.__cvSnap = { after, top100: r1, friends: r2 };
  return { after, top100_lines: r1.split('\n').length, friends_lines: r2.split('\n').length };
})();
