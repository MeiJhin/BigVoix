import sys
names = {
 'ref': dict(comp='Comp',low='EQ-Low',mid='EQ-Mid',hi='EQ-Hi',air='EQ-Air',deess='De-ess',drive='Drive',phone='Phone',
   chorus='Chorus',doubler='Doubler',dsend='Delay Mix',dfeed='Delay Feedback',dfilter='Delay Filter',dtime='Delay Time',
   dpp='Delay Ping-Pong',short='Short Level',small='Small Level',big='Big Level',lush='Lush Level'),
 'bigvoix': dict(comp='COMP',low='EQ Low',mid='EQ Mid',hi='EQ Hi',air='EQ Air (Dynamic)',deess='De-ess',drive='Drive',phone='Phone',
   chorus='Chorus',doubler='Doubler',dsend='Delay Send',dfeed='Delay Feed',dfilter='Delay Filter',dtime='Delay Time Division',
   dpp='Delay Ping-Pong',short='Short Reverb Send',small='Small Reverb Send',big='Big Reverb Send',lush='Lush Reverb Send'),
}
neutral = dict(comp='0',low='0',mid='0',hi='0',air='0',deess='0',drive='0',phone='0',chorus='0',doubler='0',
               dsend='0',dfeed='0',dfilter='0',dtime='1/4',dpp='On',short='0',small='0',big='0',lush='0')
dly = dict(dsend='100',dfeed='30',dfilter='50',dtime='1/4')
jobs = [('neutre',{}),('comp030',dict(comp='30')),('comp050',dict(comp='50')),('comp070',dict(comp='70')),('comp100',dict(comp='100')),
 ('air_p15',dict(air='15')),('air_m15',dict(air='-15')),('deess050',dict(deess='50')),('deess100',dict(deess='100')),
 ('low_p15',dict(low='15')),('low_m15',dict(low='-15')),('mid_p15',dict(mid='15')),('mid_m15',dict(mid='-15')),
 ('hi_p15',dict(hi='15')),('hi_m15',dict(hi='-15')),
 ('drive050',dict(drive='50')),('drive100',dict(drive='100')),('phone050',dict(phone='50')),('phone100',dict(phone='100')),
 ('megaphone',dict(drive='100',phone='100')),('doubler100',dict(doubler='100')),('chorus100',dict(chorus='100')),
 ('short100',dict(short='100')),('small100',dict(small='100')),('big100',dict(big='100')),('lush100',dict(lush='100')),
 ('delay100',dly),('delay100_mono',dict(dly,dpp='Off')),
 ('defaults',None)]
for plug in names:
    with open(f'jobs_{plug}.txt','w') as f:
        for name,over in jobs:
            if over is None: f.write(f'{plug}_{name}\n'); continue
            s=dict(neutral,**over)
            f.write(f'{plug}_{name} | ' + ' | '.join(f'{names[plug][k]}={v}' for k,v in s.items()) + '\n')
