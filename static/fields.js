export const FIELDS = {name:'Name',country:'Country',course:'Course',last_study:'Last study',marks:'Marks',english_test:'English test',budget:'Budget per year',callback_at:'Call back',language:'Language',questions:'Open questions'}
export function show(key, value) {
  if (key !== 'callback_at' || !value) return value || ''
  const d = new Date(value.slice(0, 16) + 'Z')            // the time is already in the office's time zone
  return d.toLocaleString('en-GB', {weekday:'long', day:'numeric', month:'long', hour:'2-digit', minute:'2-digit', timeZone:'UTC'})
}
