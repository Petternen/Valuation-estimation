// Lokal PeerJS-tjeneste for rom.test.mjs. Egen prosess, fordi biblioteket ikke kan stoppes helt innenfra.
const { PeerServer } = require('peer');
PeerServer({ port: 0, host: '127.0.0.1', path: '/' }, s => process.send(s.address().port));
process.on('disconnect', () => process.exit());
