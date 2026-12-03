// MapYourShow booth-staff export. Run in the browser console on a show's exhibitor list page
// (https://<show>.mapyourshow.com/...) while you are LOGGED IN to the planner.
// Use it only on portals you have legitimate access to, within the event's terms.
//
// It collects exhibitor ids from the links on the current page (scroll the list to the end
// first, or use the "show all" view), fetches each detail page from this tab (your session),
// extracts the embedded `onlinecontactsdata` array, and downloads mapyourshow_booth_staff.json.
(async () => {
  const ids = [...new Set([...document.querySelectorAll('a[href*="exhid="]')]
    .map(a => new URL(a.href, location.href).searchParams.get('exhid')).filter(Boolean))];
  console.log(`exhibitors on this page: ${ids.length}`);

  const arrayAfter = (html, marker) => {          // bracket-match the JSON array after `marker`
    const i = html.indexOf(marker); if (i < 0) return [];
    const s = html.indexOf('[', i); let d = 0, q = '', esc = false;
    for (let j = s; j < html.length; j++) {
      const c = html[j];
      if (q) { if (esc) esc = false; else if (c === '\\') esc = true; else if (c === q) q = ''; }
      else if (c === '"' || c === "'") q = c;
      else if (c === '[') d++;
      else if (c === ']' && --d === 0) { try { return JSON.parse(html.slice(s, j + 1)); } catch { return []; } }
    }
    return [];
  };

  const out = [];
  for (let k = 0; k < ids.length; k += 10) {      // 10 at a time keeps it polite
    const batch = ids.slice(k, k + 10);
    const pages = await Promise.all(batch.map(id =>
      fetch(`/8_0/exhibitor/exhibitor-details.cfm?exhid=${id}`, { credentials: 'include' })
        .then(r => r.text()).catch(() => '')));
    pages.forEach((html, n) => {
      const name = (html.match(/exhname\s*[:=]\s*['"](.+?)['"]/) || [])[1] || '';
      out.push({ exhid: batch[n], exhname: name, contacts: arrayAfter(html, 'onlinecontactsdata') });
    });
    console.log(`${Math.min(k + 10, ids.length)}/${ids.length}`);
    await new Promise(r => setTimeout(r, 500));
  }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], { type: 'application/json' }));
  a.download = 'mapyourshow_booth_staff.json';
  a.click();
  console.log(`done: ${out.filter(o => o.contacts.length).length} exhibitors list at least one contact`);
})();
