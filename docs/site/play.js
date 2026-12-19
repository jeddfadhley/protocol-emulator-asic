// Playable opening (playable.html, playable.css). One IIFE, no globals. Every trace is drawn from the recording in DATA
// (uart-all-bytes.json, made by make_data.py from the chip's reference model): the line starts high, each edge toggles it.
(function () {
"use strict";
const root = document.querySelector(".play");
if (!root) return;
const DATA = {"note":"Chip reference model; tick 0 = pull completes; start bit falls at tick 1; a reader looks in the middle of each bit","programs":{"branching":{"ticks_per_bit":8,"misread":37,"bytes":[{"edges":[1,71],"read":0,"stop":1},{"edges":[1,9,18,72],"read":1,"stop":1},{"edges":[1,17,26,72],"read":2,"stop":1},{"edges":[1,9,27,73],"read":3,"stop":1},{"edges":[1,25,34,72],"read":4,"stop":1},{"edges":[1,9,18,26,35,73],"read":5,"stop":1},{"edges":[1,17,35,73],"read":6,"stop":1},{"edges":[1,9,36,74],"read":7,"stop":1},{"edges":[1,33,42,72],"read":8,"stop":1},{"edges":[1,9,18,34,43,73],"read":9,"stop":1},{"edges":[1,17,26,34,43,73],"read":10,"stop":1},{"edges":[1,9,27,35,44,74],"read":11,"stop":1},{"edges":[1,25,43,73],"read":12,"stop":1},{"edges":[1,9,18,26,44,74],"read":13,"stop":1},{"edges":[1,17,44,74],"read":14,"stop":1},{"edges":[1,9,45,75],"read":15,"stop":1},{"edges":[1,41,50,72],"read":16,"stop":1},{"edges":[1,9,18,42,51,73],"read":17,"stop":1},{"edges":[1,17,26,42,51,73],"read":18,"stop":1},{"edges":[1,9,27,43,52,74],"read":19,"stop":1},{"edges":[1,25,34,42,51,73],"read":20,"stop":1},{"edges":[1,9,18,26,35,43,52,74],"read":21,"stop":1},{"edges":[1,17,35,43,52,74],"read":22,"stop":1},{"edges":[1,9,36,44,53,75],"read":23,"stop":1},{"edges":[1,33,51,73],"read":24,"stop":1},{"edges":[1,9,18,34,52,74],"read":25,"stop":1},{"edges":[1,17,26,34,52,74],"read":26,"stop":1},{"edges":[1,9,27,35,53,75],"read":27,"stop":1},{"edges":[1,25,52,74],"read":28,"stop":1},{"edges":[1,9,18,26,53,75],"read":29,"stop":1},{"edges":[1,17,53,75],"read":30,"stop":1},{"edges":[1,9,54,76],"read":63,"stop":1},{"edges":[1,49,58,72],"read":32,"stop":1},{"edges":[1,9,18,50,59,73],"read":33,"stop":1},{"edges":[1,17,26,50,59,73],"read":34,"stop":1},{"edges":[1,9,27,51,60,74],"read":35,"stop":1},{"edges":[1,25,34,50,59,73],"read":36,"stop":1},{"edges":[1,9,18,26,35,51,60,74],"read":37,"stop":1},{"edges":[1,17,35,51,60,74],"read":38,"stop":1},{"edges":[1,9,36,52,61,75],"read":39,"stop":1},{"edges":[1,33,42,50,59,73],"read":40,"stop":1},{"edges":[1,9,18,34,43,51,60,74],"read":41,"stop":1},{"edges":[1,17,26,34,43,51,60,74],"read":42,"stop":1},{"edges":[1,9,27,35,44,52,61,75],"read":43,"stop":1},{"edges":[1,25,43,51,60,74],"read":44,"stop":1},{"edges":[1,9,18,26,44,52,61,75],"read":45,"stop":1},{"edges":[1,17,44,52,61,75],"read":46,"stop":1},{"edges":[1,9,45,53,62,76],"read":111,"stop":1},{"edges":[1,41,59,73],"read":48,"stop":1},{"edges":[1,9,18,42,60,74],"read":49,"stop":1},{"edges":[1,17,26,42,60,74],"read":50,"stop":1},{"edges":[1,9,27,43,61,75],"read":51,"stop":1},{"edges":[1,25,34,42,60,74],"read":52,"stop":1},{"edges":[1,9,18,26,35,43,61,75],"read":53,"stop":1},{"edges":[1,17,35,43,61,75],"read":54,"stop":1},{"edges":[1,9,36,44,62,76],"read":119,"stop":1},{"edges":[1,33,60,74],"read":56,"stop":1},{"edges":[1,9,18,34,61,75],"read":57,"stop":1},{"edges":[1,17,26,34,61,75],"read":58,"stop":1},{"edges":[1,9,27,35,62,76],"read":123,"stop":1},{"edges":[1,25,61,75],"read":60,"stop":1},{"edges":[1,9,18,26,62,76],"read":125,"stop":1},{"edges":[1,17,62,76],"read":126,"stop":1},{"edges":[1,9,63,77],"read":127,"stop":1},{"edges":[1,57,66,72],"read":64,"stop":1},{"edges":[1,9,18,58,67,73],"read":65,"stop":1},{"edges":[1,17,26,58,67,73],"read":66,"stop":1},{"edges":[1,9,27,59,68,74],"read":67,"stop":1},{"edges":[1,25,34,58,67,73],"read":68,"stop":1},{"edges":[1,9,18,26,35,59,68,74],"read":69,"stop":1},{"edges":[1,17,35,59,68,74],"read":70,"stop":1},{"edges":[1,9,36,60,69,75],"read":71,"stop":1},{"edges":[1,33,42,58,67,73],"read":72,"stop":1},{"edges":[1,9,18,34,43,59,68,74],"read":73,"stop":1},{"edges":[1,17,26,34,43,59,68,74],"read":74,"stop":1},{"edges":[1,9,27,35,44,60,69,75],"read":75,"stop":1},{"edges":[1,25,43,59,68,74],"read":76,"stop":1},{"edges":[1,9,18,26,44,60,69,75],"read":77,"stop":1},{"edges":[1,17,44,60,69,75],"read":78,"stop":1},{"edges":[1,9,45,61,70,76],"read":207,"stop":1},{"edges":[1,41,50,58,67,73],"read":80,"stop":1},{"edges":[1,9,18,42,51,59,68,74],"read":81,"stop":1},{"edges":[1,17,26,42,51,59,68,74],"read":82,"stop":1},{"edges":[1,9,27,43,52,60,69,75],"read":83,"stop":1},{"edges":[1,25,34,42,51,59,68,74],"read":84,"stop":1},{"edges":[1,9,18,26,35,43,52,60,69,75],"read":85,"stop":1},{"edges":[1,17,35,43,52,60,69,75],"read":86,"stop":1},{"edges":[1,9,36,44,53,61,70,76],"read":215,"stop":1},{"edges":[1,33,51,59,68,74],"read":88,"stop":1},{"edges":[1,9,18,34,52,60,69,75],"read":89,"stop":1},{"edges":[1,17,26,34,52,60,69,75],"read":90,"stop":1},{"edges":[1,9,27,35,53,61,70,76],"read":219,"stop":1},{"edges":[1,25,52,60,69,75],"read":92,"stop":1},{"edges":[1,9,18,26,53,61,70,76],"read":221,"stop":1},{"edges":[1,17,53,61,70,76],"read":222,"stop":1},{"edges":[1,9,54,62,71,77],"read":191,"stop":1},{"edges":[1,49,67,73],"read":96,"stop":1},{"edges":[1,9,18,50,68,74],"read":97,"stop":1},{"edges":[1,17,26,50,68,74],"read":98,"stop":1},{"edges":[1,9,27,51,69,75],"read":99,"stop":1},{"edges":[1,25,34,50,68,74],"read":100,"stop":1},{"edges":[1,9,18,26,35,51,69,75],"read":101,"stop":1},{"edges":[1,17,35,51,69,75],"read":102,"stop":1},{"edges":[1,9,36,52,70,76],"read":231,"stop":1},{"edges":[1,33,42,50,68,74],"read":104,"stop":1},{"edges":[1,9,18,34,43,51,69,75],"read":105,"stop":1},{"edges":[1,17,26,34,43,51,69,75],"read":106,"stop":1},{"edges":[1,9,27,35,44,52,70,76],"read":235,"stop":1},{"edges":[1,25,43,51,69,75],"read":108,"stop":1},{"edges":[1,9,18,26,44,52,70,76],"read":237,"stop":1},{"edges":[1,17,44,52,70,76],"read":238,"stop":1},{"edges":[1,9,45,53,71,77],"read":239,"stop":1},{"edges":[1,41,68,74],"read":112,"stop":1},{"edges":[1,9,18,42,69,75],"read":113,"stop":1},{"edges":[1,17,26,42,69,75],"read":114,"stop":1},{"edges":[1,9,27,43,70,76],"read":243,"stop":1},{"edges":[1,25,34,42,69,75],"read":116,"stop":1},{"edges":[1,9,18,26,35,43,70,76],"read":245,"stop":1},{"edges":[1,17,35,43,70,76],"read":246,"stop":1},{"edges":[1,9,36,44,71,77],"read":247,"stop":1},{"edges":[1,33,69,75],"read":120,"stop":1},{"edges":[1,9,18,34,70,76],"read":249,"stop":1},{"edges":[1,17,26,34,70,76],"read":250,"stop":1},{"edges":[1,9,27,35,71,77],"read":251,"stop":1},{"edges":[1,25,70,76],"read":252,"stop":1},{"edges":[1,9,18,26,71,77],"read":253,"stop":1},{"edges":[1,17,71,77],"read":254,"stop":1},{"edges":[1,9,72,78],"read":255,"stop":0},{"edges":[1,65],"read":128,"stop":1},{"edges":[1,9,18,66],"read":129,"stop":1},{"edges":[1,17,26,66],"read":130,"stop":1},{"edges":[1,9,27,67],"read":131,"stop":1},{"edges":[1,25,34,66],"read":132,"stop":1},{"edges":[1,9,18,26,35,67],"read":133,"stop":1},{"edges":[1,17,35,67],"read":134,"stop":1},{"edges":[1,9,36,68],"read":135,"stop":1},{"edges":[1,33,42,66],"read":136,"stop":1},{"edges":[1,9,18,34,43,67],"read":137,"stop":1},{"edges":[1,17,26,34,43,67],"read":138,"stop":1},{"edges":[1,9,27,35,44,68],"read":139,"stop":1},{"edges":[1,25,43,67],"read":140,"stop":1},{"edges":[1,9,18,26,44,68],"read":141,"stop":1},{"edges":[1,17,44,68],"read":142,"stop":1},{"edges":[1,9,45,69],"read":143,"stop":1},{"edges":[1,41,50,66],"read":144,"stop":1},{"edges":[1,9,18,42,51,67],"read":145,"stop":1},{"edges":[1,17,26,42,51,67],"read":146,"stop":1},{"edges":[1,9,27,43,52,68],"read":147,"stop":1},{"edges":[1,25,34,42,51,67],"read":148,"stop":1},{"edges":[1,9,18,26,35,43,52,68],"read":149,"stop":1},{"edges":[1,17,35,43,52,68],"read":150,"stop":1},{"edges":[1,9,36,44,53,69],"read":151,"stop":1},{"edges":[1,33,51,67],"read":152,"stop":1},{"edges":[1,9,18,34,52,68],"read":153,"stop":1},{"edges":[1,17,26,34,52,68],"read":154,"stop":1},{"edges":[1,9,27,35,53,69],"read":155,"stop":1},{"edges":[1,25,52,68],"read":156,"stop":1},{"edges":[1,9,18,26,53,69],"read":157,"stop":1},{"edges":[1,17,53,69],"read":158,"stop":1},{"edges":[1,9,54,70],"read":63,"stop":1},{"edges":[1,49,58,66],"read":160,"stop":1},{"edges":[1,9,18,50,59,67],"read":161,"stop":1},{"edges":[1,17,26,50,59,67],"read":162,"stop":1},{"edges":[1,9,27,51,60,68],"read":163,"stop":1},{"edges":[1,25,34,50,59,67],"read":164,"stop":1},{"edges":[1,9,18,26,35,51,60,68],"read":165,"stop":1},{"edges":[1,17,35,51,60,68],"read":166,"stop":1},{"edges":[1,9,36,52,61,69],"read":167,"stop":1},{"edges":[1,33,42,50,59,67],"read":168,"stop":1},{"edges":[1,9,18,34,43,51,60,68],"read":169,"stop":1},{"edges":[1,17,26,34,43,51,60,68],"read":170,"stop":1},{"edges":[1,9,27,35,44,52,61,69],"read":171,"stop":1},{"edges":[1,25,43,51,60,68],"read":172,"stop":1},{"edges":[1,9,18,26,44,52,61,69],"read":173,"stop":1},{"edges":[1,17,44,52,61,69],"read":174,"stop":1},{"edges":[1,9,45,53,62,70],"read":111,"stop":1},{"edges":[1,41,59,67],"read":176,"stop":1},{"edges":[1,9,18,42,60,68],"read":177,"stop":1},{"edges":[1,17,26,42,60,68],"read":178,"stop":1},{"edges":[1,9,27,43,61,69],"read":179,"stop":1},{"edges":[1,25,34,42,60,68],"read":180,"stop":1},{"edges":[1,9,18,26,35,43,61,69],"read":181,"stop":1},{"edges":[1,17,35,43,61,69],"read":182,"stop":1},{"edges":[1,9,36,44,62,70],"read":119,"stop":1},{"edges":[1,33,60,68],"read":184,"stop":1},{"edges":[1,9,18,34,61,69],"read":185,"stop":1},{"edges":[1,17,26,34,61,69],"read":186,"stop":1},{"edges":[1,9,27,35,62,70],"read":123,"stop":1},{"edges":[1,25,61,69],"read":188,"stop":1},{"edges":[1,9,18,26,62,70],"read":125,"stop":1},{"edges":[1,17,62,70],"read":126,"stop":1},{"edges":[1,9,63,71],"read":127,"stop":1},{"edges":[1,57],"read":192,"stop":1},{"edges":[1,9,18,58],"read":193,"stop":1},{"edges":[1,17,26,58],"read":194,"stop":1},{"edges":[1,9,27,59],"read":195,"stop":1},{"edges":[1,25,34,58],"read":196,"stop":1},{"edges":[1,9,18,26,35,59],"read":197,"stop":1},{"edges":[1,17,35,59],"read":198,"stop":1},{"edges":[1,9,36,60],"read":199,"stop":1},{"edges":[1,33,42,58],"read":200,"stop":1},{"edges":[1,9,18,34,43,59],"read":201,"stop":1},{"edges":[1,17,26,34,43,59],"read":202,"stop":1},{"edges":[1,9,27,35,44,60],"read":203,"stop":1},{"edges":[1,25,43,59],"read":204,"stop":1},{"edges":[1,9,18,26,44,60],"read":205,"stop":1},{"edges":[1,17,44,60],"read":206,"stop":1},{"edges":[1,9,45,61],"read":207,"stop":1},{"edges":[1,41,50,58],"read":208,"stop":1},{"edges":[1,9,18,42,51,59],"read":209,"stop":1},{"edges":[1,17,26,42,51,59],"read":210,"stop":1},{"edges":[1,9,27,43,52,60],"read":211,"stop":1},{"edges":[1,25,34,42,51,59],"read":212,"stop":1},{"edges":[1,9,18,26,35,43,52,60],"read":213,"stop":1},{"edges":[1,17,35,43,52,60],"read":214,"stop":1},{"edges":[1,9,36,44,53,61],"read":215,"stop":1},{"edges":[1,33,51,59],"read":216,"stop":1},{"edges":[1,9,18,34,52,60],"read":217,"stop":1},{"edges":[1,17,26,34,52,60],"read":218,"stop":1},{"edges":[1,9,27,35,53,61],"read":219,"stop":1},{"edges":[1,25,52,60],"read":220,"stop":1},{"edges":[1,9,18,26,53,61],"read":221,"stop":1},{"edges":[1,17,53,61],"read":222,"stop":1},{"edges":[1,9,54,62],"read":191,"stop":1},{"edges":[1,49],"read":224,"stop":1},{"edges":[1,9,18,50],"read":225,"stop":1},{"edges":[1,17,26,50],"read":226,"stop":1},{"edges":[1,9,27,51],"read":227,"stop":1},{"edges":[1,25,34,50],"read":228,"stop":1},{"edges":[1,9,18,26,35,51],"read":229,"stop":1},{"edges":[1,17,35,51],"read":230,"stop":1},{"edges":[1,9,36,52],"read":231,"stop":1},{"edges":[1,33,42,50],"read":232,"stop":1},{"edges":[1,9,18,34,43,51],"read":233,"stop":1},{"edges":[1,17,26,34,43,51],"read":234,"stop":1},{"edges":[1,9,27,35,44,52],"read":235,"stop":1},{"edges":[1,25,43,51],"read":236,"stop":1},{"edges":[1,9,18,26,44,52],"read":237,"stop":1},{"edges":[1,17,44,52],"read":238,"stop":1},{"edges":[1,9,45,53],"read":239,"stop":1},{"edges":[1,41],"read":240,"stop":1},{"edges":[1,9,18,42],"read":241,"stop":1},{"edges":[1,17,26,42],"read":242,"stop":1},{"edges":[1,9,27,43],"read":243,"stop":1},{"edges":[1,25,34,42],"read":244,"stop":1},{"edges":[1,9,18,26,35,43],"read":245,"stop":1},{"edges":[1,17,35,43],"read":246,"stop":1},{"edges":[1,9,36,44],"read":247,"stop":1},{"edges":[1,33],"read":248,"stop":1},{"edges":[1,9,18,34],"read":249,"stop":1},{"edges":[1,17,26,34],"read":250,"stop":1},{"edges":[1,9,27,35],"read":251,"stop":1},{"edges":[1,25],"read":252,"stop":1},{"edges":[1,9,18,26],"read":253,"stop":1},{"edges":[1,17],"read":254,"stop":1},{"edges":[1,9],"read":255,"stop":1}]},"balanced":{"ticks_per_bit":9,"misread":0,"bytes":[{"edges":[1,79],"read":0,"stop":1},{"edges":[1,9,18,79],"read":1,"stop":1},{"edges":[1,18,27,79],"read":2,"stop":1},{"edges":[1,9,27,79],"read":3,"stop":1},{"edges":[1,27,36,79],"read":4,"stop":1},{"edges":[1,9,18,27,36,79],"read":5,"stop":1},{"edges":[1,18,36,79],"read":6,"stop":1},{"edges":[1,9,36,79],"read":7,"stop":1},{"edges":[1,36,45,79],"read":8,"stop":1},{"edges":[1,9,18,36,45,79],"read":9,"stop":1},{"edges":[1,18,27,36,45,79],"read":10,"stop":1},{"edges":[1,9,27,36,45,79],"read":11,"stop":1},{"edges":[1,27,45,79],"read":12,"stop":1},{"edges":[1,9,18,27,45,79],"read":13,"stop":1},{"edges":[1,18,45,79],"read":14,"stop":1},{"edges":[1,9,45,79],"read":15,"stop":1},{"edges":[1,45,54,79],"read":16,"stop":1},{"edges":[1,9,18,45,54,79],"read":17,"stop":1},{"edges":[1,18,27,45,54,79],"read":18,"stop":1},{"edges":[1,9,27,45,54,79],"read":19,"stop":1},{"edges":[1,27,36,45,54,79],"read":20,"stop":1},{"edges":[1,9,18,27,36,45,54,79],"read":21,"stop":1},{"edges":[1,18,36,45,54,79],"read":22,"stop":1},{"edges":[1,9,36,45,54,79],"read":23,"stop":1},{"edges":[1,36,54,79],"read":24,"stop":1},{"edges":[1,9,18,36,54,79],"read":25,"stop":1},{"edges":[1,18,27,36,54,79],"read":26,"stop":1},{"edges":[1,9,27,36,54,79],"read":27,"stop":1},{"edges":[1,27,54,79],"read":28,"stop":1},{"edges":[1,9,18,27,54,79],"read":29,"stop":1},{"edges":[1,18,54,79],"read":30,"stop":1},{"edges":[1,9,54,79],"read":31,"stop":1},{"edges":[1,54,63,79],"read":32,"stop":1},{"edges":[1,9,18,54,63,79],"read":33,"stop":1},{"edges":[1,18,27,54,63,79],"read":34,"stop":1},{"edges":[1,9,27,54,63,79],"read":35,"stop":1},{"edges":[1,27,36,54,63,79],"read":36,"stop":1},{"edges":[1,9,18,27,36,54,63,79],"read":37,"stop":1},{"edges":[1,18,36,54,63,79],"read":38,"stop":1},{"edges":[1,9,36,54,63,79],"read":39,"stop":1},{"edges":[1,36,45,54,63,79],"read":40,"stop":1},{"edges":[1,9,18,36,45,54,63,79],"read":41,"stop":1},{"edges":[1,18,27,36,45,54,63,79],"read":42,"stop":1},{"edges":[1,9,27,36,45,54,63,79],"read":43,"stop":1},{"edges":[1,27,45,54,63,79],"read":44,"stop":1},{"edges":[1,9,18,27,45,54,63,79],"read":45,"stop":1},{"edges":[1,18,45,54,63,79],"read":46,"stop":1},{"edges":[1,9,45,54,63,79],"read":47,"stop":1},{"edges":[1,45,63,79],"read":48,"stop":1},{"edges":[1,9,18,45,63,79],"read":49,"stop":1},{"edges":[1,18,27,45,63,79],"read":50,"stop":1},{"edges":[1,9,27,45,63,79],"read":51,"stop":1},{"edges":[1,27,36,45,63,79],"read":52,"stop":1},{"edges":[1,9,18,27,36,45,63,79],"read":53,"stop":1},{"edges":[1,18,36,45,63,79],"read":54,"stop":1},{"edges":[1,9,36,45,63,79],"read":55,"stop":1},{"edges":[1,36,63,79],"read":56,"stop":1},{"edges":[1,9,18,36,63,79],"read":57,"stop":1},{"edges":[1,18,27,36,63,79],"read":58,"stop":1},{"edges":[1,9,27,36,63,79],"read":59,"stop":1},{"edges":[1,27,63,79],"read":60,"stop":1},{"edges":[1,9,18,27,63,79],"read":61,"stop":1},{"edges":[1,18,63,79],"read":62,"stop":1},{"edges":[1,9,63,79],"read":63,"stop":1},{"edges":[1,63,72,79],"read":64,"stop":1},{"edges":[1,9,18,63,72,79],"read":65,"stop":1},{"edges":[1,18,27,63,72,79],"read":66,"stop":1},{"edges":[1,9,27,63,72,79],"read":67,"stop":1},{"edges":[1,27,36,63,72,79],"read":68,"stop":1},{"edges":[1,9,18,27,36,63,72,79],"read":69,"stop":1},{"edges":[1,18,36,63,72,79],"read":70,"stop":1},{"edges":[1,9,36,63,72,79],"read":71,"stop":1},{"edges":[1,36,45,63,72,79],"read":72,"stop":1},{"edges":[1,9,18,36,45,63,72,79],"read":73,"stop":1},{"edges":[1,18,27,36,45,63,72,79],"read":74,"stop":1},{"edges":[1,9,27,36,45,63,72,79],"read":75,"stop":1},{"edges":[1,27,45,63,72,79],"read":76,"stop":1},{"edges":[1,9,18,27,45,63,72,79],"read":77,"stop":1},{"edges":[1,18,45,63,72,79],"read":78,"stop":1},{"edges":[1,9,45,63,72,79],"read":79,"stop":1},{"edges":[1,45,54,63,72,79],"read":80,"stop":1},{"edges":[1,9,18,45,54,63,72,79],"read":81,"stop":1},{"edges":[1,18,27,45,54,63,72,79],"read":82,"stop":1},{"edges":[1,9,27,45,54,63,72,79],"read":83,"stop":1},{"edges":[1,27,36,45,54,63,72,79],"read":84,"stop":1},{"edges":[1,9,18,27,36,45,54,63,72,79],"read":85,"stop":1},{"edges":[1,18,36,45,54,63,72,79],"read":86,"stop":1},{"edges":[1,9,36,45,54,63,72,79],"read":87,"stop":1},{"edges":[1,36,54,63,72,79],"read":88,"stop":1},{"edges":[1,9,18,36,54,63,72,79],"read":89,"stop":1},{"edges":[1,18,27,36,54,63,72,79],"read":90,"stop":1},{"edges":[1,9,27,36,54,63,72,79],"read":91,"stop":1},{"edges":[1,27,54,63,72,79],"read":92,"stop":1},{"edges":[1,9,18,27,54,63,72,79],"read":93,"stop":1},{"edges":[1,18,54,63,72,79],"read":94,"stop":1},{"edges":[1,9,54,63,72,79],"read":95,"stop":1},{"edges":[1,54,72,79],"read":96,"stop":1},{"edges":[1,9,18,54,72,79],"read":97,"stop":1},{"edges":[1,18,27,54,72,79],"read":98,"stop":1},{"edges":[1,9,27,54,72,79],"read":99,"stop":1},{"edges":[1,27,36,54,72,79],"read":100,"stop":1},{"edges":[1,9,18,27,36,54,72,79],"read":101,"stop":1},{"edges":[1,18,36,54,72,79],"read":102,"stop":1},{"edges":[1,9,36,54,72,79],"read":103,"stop":1},{"edges":[1,36,45,54,72,79],"read":104,"stop":1},{"edges":[1,9,18,36,45,54,72,79],"read":105,"stop":1},{"edges":[1,18,27,36,45,54,72,79],"read":106,"stop":1},{"edges":[1,9,27,36,45,54,72,79],"read":107,"stop":1},{"edges":[1,27,45,54,72,79],"read":108,"stop":1},{"edges":[1,9,18,27,45,54,72,79],"read":109,"stop":1},{"edges":[1,18,45,54,72,79],"read":110,"stop":1},{"edges":[1,9,45,54,72,79],"read":111,"stop":1},{"edges":[1,45,72,79],"read":112,"stop":1},{"edges":[1,9,18,45,72,79],"read":113,"stop":1},{"edges":[1,18,27,45,72,79],"read":114,"stop":1},{"edges":[1,9,27,45,72,79],"read":115,"stop":1},{"edges":[1,27,36,45,72,79],"read":116,"stop":1},{"edges":[1,9,18,27,36,45,72,79],"read":117,"stop":1},{"edges":[1,18,36,45,72,79],"read":118,"stop":1},{"edges":[1,9,36,45,72,79],"read":119,"stop":1},{"edges":[1,36,72,79],"read":120,"stop":1},{"edges":[1,9,18,36,72,79],"read":121,"stop":1},{"edges":[1,18,27,36,72,79],"read":122,"stop":1},{"edges":[1,9,27,36,72,79],"read":123,"stop":1},{"edges":[1,27,72,79],"read":124,"stop":1},{"edges":[1,9,18,27,72,79],"read":125,"stop":1},{"edges":[1,18,72,79],"read":126,"stop":1},{"edges":[1,9,72,79],"read":127,"stop":1},{"edges":[1,72],"read":128,"stop":1},{"edges":[1,9,18,72],"read":129,"stop":1},{"edges":[1,18,27,72],"read":130,"stop":1},{"edges":[1,9,27,72],"read":131,"stop":1},{"edges":[1,27,36,72],"read":132,"stop":1},{"edges":[1,9,18,27,36,72],"read":133,"stop":1},{"edges":[1,18,36,72],"read":134,"stop":1},{"edges":[1,9,36,72],"read":135,"stop":1},{"edges":[1,36,45,72],"read":136,"stop":1},{"edges":[1,9,18,36,45,72],"read":137,"stop":1},{"edges":[1,18,27,36,45,72],"read":138,"stop":1},{"edges":[1,9,27,36,45,72],"read":139,"stop":1},{"edges":[1,27,45,72],"read":140,"stop":1},{"edges":[1,9,18,27,45,72],"read":141,"stop":1},{"edges":[1,18,45,72],"read":142,"stop":1},{"edges":[1,9,45,72],"read":143,"stop":1},{"edges":[1,45,54,72],"read":144,"stop":1},{"edges":[1,9,18,45,54,72],"read":145,"stop":1},{"edges":[1,18,27,45,54,72],"read":146,"stop":1},{"edges":[1,9,27,45,54,72],"read":147,"stop":1},{"edges":[1,27,36,45,54,72],"read":148,"stop":1},{"edges":[1,9,18,27,36,45,54,72],"read":149,"stop":1},{"edges":[1,18,36,45,54,72],"read":150,"stop":1},{"edges":[1,9,36,45,54,72],"read":151,"stop":1},{"edges":[1,36,54,72],"read":152,"stop":1},{"edges":[1,9,18,36,54,72],"read":153,"stop":1},{"edges":[1,18,27,36,54,72],"read":154,"stop":1},{"edges":[1,9,27,36,54,72],"read":155,"stop":1},{"edges":[1,27,54,72],"read":156,"stop":1},{"edges":[1,9,18,27,54,72],"read":157,"stop":1},{"edges":[1,18,54,72],"read":158,"stop":1},{"edges":[1,9,54,72],"read":159,"stop":1},{"edges":[1,54,63,72],"read":160,"stop":1},{"edges":[1,9,18,54,63,72],"read":161,"stop":1},{"edges":[1,18,27,54,63,72],"read":162,"stop":1},{"edges":[1,9,27,54,63,72],"read":163,"stop":1},{"edges":[1,27,36,54,63,72],"read":164,"stop":1},{"edges":[1,9,18,27,36,54,63,72],"read":165,"stop":1},{"edges":[1,18,36,54,63,72],"read":166,"stop":1},{"edges":[1,9,36,54,63,72],"read":167,"stop":1},{"edges":[1,36,45,54,63,72],"read":168,"stop":1},{"edges":[1,9,18,36,45,54,63,72],"read":169,"stop":1},{"edges":[1,18,27,36,45,54,63,72],"read":170,"stop":1},{"edges":[1,9,27,36,45,54,63,72],"read":171,"stop":1},{"edges":[1,27,45,54,63,72],"read":172,"stop":1},{"edges":[1,9,18,27,45,54,63,72],"read":173,"stop":1},{"edges":[1,18,45,54,63,72],"read":174,"stop":1},{"edges":[1,9,45,54,63,72],"read":175,"stop":1},{"edges":[1,45,63,72],"read":176,"stop":1},{"edges":[1,9,18,45,63,72],"read":177,"stop":1},{"edges":[1,18,27,45,63,72],"read":178,"stop":1},{"edges":[1,9,27,45,63,72],"read":179,"stop":1},{"edges":[1,27,36,45,63,72],"read":180,"stop":1},{"edges":[1,9,18,27,36,45,63,72],"read":181,"stop":1},{"edges":[1,18,36,45,63,72],"read":182,"stop":1},{"edges":[1,9,36,45,63,72],"read":183,"stop":1},{"edges":[1,36,63,72],"read":184,"stop":1},{"edges":[1,9,18,36,63,72],"read":185,"stop":1},{"edges":[1,18,27,36,63,72],"read":186,"stop":1},{"edges":[1,9,27,36,63,72],"read":187,"stop":1},{"edges":[1,27,63,72],"read":188,"stop":1},{"edges":[1,9,18,27,63,72],"read":189,"stop":1},{"edges":[1,18,63,72],"read":190,"stop":1},{"edges":[1,9,63,72],"read":191,"stop":1},{"edges":[1,63],"read":192,"stop":1},{"edges":[1,9,18,63],"read":193,"stop":1},{"edges":[1,18,27,63],"read":194,"stop":1},{"edges":[1,9,27,63],"read":195,"stop":1},{"edges":[1,27,36,63],"read":196,"stop":1},{"edges":[1,9,18,27,36,63],"read":197,"stop":1},{"edges":[1,18,36,63],"read":198,"stop":1},{"edges":[1,9,36,63],"read":199,"stop":1},{"edges":[1,36,45,63],"read":200,"stop":1},{"edges":[1,9,18,36,45,63],"read":201,"stop":1},{"edges":[1,18,27,36,45,63],"read":202,"stop":1},{"edges":[1,9,27,36,45,63],"read":203,"stop":1},{"edges":[1,27,45,63],"read":204,"stop":1},{"edges":[1,9,18,27,45,63],"read":205,"stop":1},{"edges":[1,18,45,63],"read":206,"stop":1},{"edges":[1,9,45,63],"read":207,"stop":1},{"edges":[1,45,54,63],"read":208,"stop":1},{"edges":[1,9,18,45,54,63],"read":209,"stop":1},{"edges":[1,18,27,45,54,63],"read":210,"stop":1},{"edges":[1,9,27,45,54,63],"read":211,"stop":1},{"edges":[1,27,36,45,54,63],"read":212,"stop":1},{"edges":[1,9,18,27,36,45,54,63],"read":213,"stop":1},{"edges":[1,18,36,45,54,63],"read":214,"stop":1},{"edges":[1,9,36,45,54,63],"read":215,"stop":1},{"edges":[1,36,54,63],"read":216,"stop":1},{"edges":[1,9,18,36,54,63],"read":217,"stop":1},{"edges":[1,18,27,36,54,63],"read":218,"stop":1},{"edges":[1,9,27,36,54,63],"read":219,"stop":1},{"edges":[1,27,54,63],"read":220,"stop":1},{"edges":[1,9,18,27,54,63],"read":221,"stop":1},{"edges":[1,18,54,63],"read":222,"stop":1},{"edges":[1,9,54,63],"read":223,"stop":1},{"edges":[1,54],"read":224,"stop":1},{"edges":[1,9,18,54],"read":225,"stop":1},{"edges":[1,18,27,54],"read":226,"stop":1},{"edges":[1,9,27,54],"read":227,"stop":1},{"edges":[1,27,36,54],"read":228,"stop":1},{"edges":[1,9,18,27,36,54],"read":229,"stop":1},{"edges":[1,18,36,54],"read":230,"stop":1},{"edges":[1,9,36,54],"read":231,"stop":1},{"edges":[1,36,45,54],"read":232,"stop":1},{"edges":[1,9,18,36,45,54],"read":233,"stop":1},{"edges":[1,18,27,36,45,54],"read":234,"stop":1},{"edges":[1,9,27,36,45,54],"read":235,"stop":1},{"edges":[1,27,45,54],"read":236,"stop":1},{"edges":[1,9,18,27,45,54],"read":237,"stop":1},{"edges":[1,18,45,54],"read":238,"stop":1},{"edges":[1,9,45,54],"read":239,"stop":1},{"edges":[1,45],"read":240,"stop":1},{"edges":[1,9,18,45],"read":241,"stop":1},{"edges":[1,18,27,45],"read":242,"stop":1},{"edges":[1,9,27,45],"read":243,"stop":1},{"edges":[1,27,36,45],"read":244,"stop":1},{"edges":[1,9,18,27,36,45],"read":245,"stop":1},{"edges":[1,18,36,45],"read":246,"stop":1},{"edges":[1,9,36,45],"read":247,"stop":1},{"edges":[1,36],"read":248,"stop":1},{"edges":[1,9,18,36],"read":249,"stop":1},{"edges":[1,18,27,36],"read":250,"stop":1},{"edges":[1,9,27,36],"read":251,"stop":1},{"edges":[1,27],"read":252,"stop":1},{"edges":[1,9,18,27],"read":253,"stop":1},{"edges":[1,18],"read":254,"stop":1},{"edges":[1,9],"read":255,"stop":1}]},"shipped":{"ticks_per_bit":8,"misread":0,"bytes":[{"edges":[1,73],"read":0,"stop":1},{"edges":[1,9,17,73],"read":1,"stop":1},{"edges":[1,17,25,73],"read":2,"stop":1},{"edges":[1,9,25,73],"read":3,"stop":1},{"edges":[1,25,33,73],"read":4,"stop":1},{"edges":[1,9,17,25,33,73],"read":5,"stop":1},{"edges":[1,17,33,73],"read":6,"stop":1},{"edges":[1,9,33,73],"read":7,"stop":1},{"edges":[1,33,41,73],"read":8,"stop":1},{"edges":[1,9,17,33,41,73],"read":9,"stop":1},{"edges":[1,17,25,33,41,73],"read":10,"stop":1},{"edges":[1,9,25,33,41,73],"read":11,"stop":1},{"edges":[1,25,41,73],"read":12,"stop":1},{"edges":[1,9,17,25,41,73],"read":13,"stop":1},{"edges":[1,17,41,73],"read":14,"stop":1},{"edges":[1,9,41,73],"read":15,"stop":1},{"edges":[1,41,49,73],"read":16,"stop":1},{"edges":[1,9,17,41,49,73],"read":17,"stop":1},{"edges":[1,17,25,41,49,73],"read":18,"stop":1},{"edges":[1,9,25,41,49,73],"read":19,"stop":1},{"edges":[1,25,33,41,49,73],"read":20,"stop":1},{"edges":[1,9,17,25,33,41,49,73],"read":21,"stop":1},{"edges":[1,17,33,41,49,73],"read":22,"stop":1},{"edges":[1,9,33,41,49,73],"read":23,"stop":1},{"edges":[1,33,49,73],"read":24,"stop":1},{"edges":[1,9,17,33,49,73],"read":25,"stop":1},{"edges":[1,17,25,33,49,73],"read":26,"stop":1},{"edges":[1,9,25,33,49,73],"read":27,"stop":1},{"edges":[1,25,49,73],"read":28,"stop":1},{"edges":[1,9,17,25,49,73],"read":29,"stop":1},{"edges":[1,17,49,73],"read":30,"stop":1},{"edges":[1,9,49,73],"read":31,"stop":1},{"edges":[1,49,57,73],"read":32,"stop":1},{"edges":[1,9,17,49,57,73],"read":33,"stop":1},{"edges":[1,17,25,49,57,73],"read":34,"stop":1},{"edges":[1,9,25,49,57,73],"read":35,"stop":1},{"edges":[1,25,33,49,57,73],"read":36,"stop":1},{"edges":[1,9,17,25,33,49,57,73],"read":37,"stop":1},{"edges":[1,17,33,49,57,73],"read":38,"stop":1},{"edges":[1,9,33,49,57,73],"read":39,"stop":1},{"edges":[1,33,41,49,57,73],"read":40,"stop":1},{"edges":[1,9,17,33,41,49,57,73],"read":41,"stop":1},{"edges":[1,17,25,33,41,49,57,73],"read":42,"stop":1},{"edges":[1,9,25,33,41,49,57,73],"read":43,"stop":1},{"edges":[1,25,41,49,57,73],"read":44,"stop":1},{"edges":[1,9,17,25,41,49,57,73],"read":45,"stop":1},{"edges":[1,17,41,49,57,73],"read":46,"stop":1},{"edges":[1,9,41,49,57,73],"read":47,"stop":1},{"edges":[1,41,57,73],"read":48,"stop":1},{"edges":[1,9,17,41,57,73],"read":49,"stop":1},{"edges":[1,17,25,41,57,73],"read":50,"stop":1},{"edges":[1,9,25,41,57,73],"read":51,"stop":1},{"edges":[1,25,33,41,57,73],"read":52,"stop":1},{"edges":[1,9,17,25,33,41,57,73],"read":53,"stop":1},{"edges":[1,17,33,41,57,73],"read":54,"stop":1},{"edges":[1,9,33,41,57,73],"read":55,"stop":1},{"edges":[1,33,57,73],"read":56,"stop":1},{"edges":[1,9,17,33,57,73],"read":57,"stop":1},{"edges":[1,17,25,33,57,73],"read":58,"stop":1},{"edges":[1,9,25,33,57,73],"read":59,"stop":1},{"edges":[1,25,57,73],"read":60,"stop":1},{"edges":[1,9,17,25,57,73],"read":61,"stop":1},{"edges":[1,17,57,73],"read":62,"stop":1},{"edges":[1,9,57,73],"read":63,"stop":1},{"edges":[1,57,65,73],"read":64,"stop":1},{"edges":[1,9,17,57,65,73],"read":65,"stop":1},{"edges":[1,17,25,57,65,73],"read":66,"stop":1},{"edges":[1,9,25,57,65,73],"read":67,"stop":1},{"edges":[1,25,33,57,65,73],"read":68,"stop":1},{"edges":[1,9,17,25,33,57,65,73],"read":69,"stop":1},{"edges":[1,17,33,57,65,73],"read":70,"stop":1},{"edges":[1,9,33,57,65,73],"read":71,"stop":1},{"edges":[1,33,41,57,65,73],"read":72,"stop":1},{"edges":[1,9,17,33,41,57,65,73],"read":73,"stop":1},{"edges":[1,17,25,33,41,57,65,73],"read":74,"stop":1},{"edges":[1,9,25,33,41,57,65,73],"read":75,"stop":1},{"edges":[1,25,41,57,65,73],"read":76,"stop":1},{"edges":[1,9,17,25,41,57,65,73],"read":77,"stop":1},{"edges":[1,17,41,57,65,73],"read":78,"stop":1},{"edges":[1,9,41,57,65,73],"read":79,"stop":1},{"edges":[1,41,49,57,65,73],"read":80,"stop":1},{"edges":[1,9,17,41,49,57,65,73],"read":81,"stop":1},{"edges":[1,17,25,41,49,57,65,73],"read":82,"stop":1},{"edges":[1,9,25,41,49,57,65,73],"read":83,"stop":1},{"edges":[1,25,33,41,49,57,65,73],"read":84,"stop":1},{"edges":[1,9,17,25,33,41,49,57,65,73],"read":85,"stop":1},{"edges":[1,17,33,41,49,57,65,73],"read":86,"stop":1},{"edges":[1,9,33,41,49,57,65,73],"read":87,"stop":1},{"edges":[1,33,49,57,65,73],"read":88,"stop":1},{"edges":[1,9,17,33,49,57,65,73],"read":89,"stop":1},{"edges":[1,17,25,33,49,57,65,73],"read":90,"stop":1},{"edges":[1,9,25,33,49,57,65,73],"read":91,"stop":1},{"edges":[1,25,49,57,65,73],"read":92,"stop":1},{"edges":[1,9,17,25,49,57,65,73],"read":93,"stop":1},{"edges":[1,17,49,57,65,73],"read":94,"stop":1},{"edges":[1,9,49,57,65,73],"read":95,"stop":1},{"edges":[1,49,65,73],"read":96,"stop":1},{"edges":[1,9,17,49,65,73],"read":97,"stop":1},{"edges":[1,17,25,49,65,73],"read":98,"stop":1},{"edges":[1,9,25,49,65,73],"read":99,"stop":1},{"edges":[1,25,33,49,65,73],"read":100,"stop":1},{"edges":[1,9,17,25,33,49,65,73],"read":101,"stop":1},{"edges":[1,17,33,49,65,73],"read":102,"stop":1},{"edges":[1,9,33,49,65,73],"read":103,"stop":1},{"edges":[1,33,41,49,65,73],"read":104,"stop":1},{"edges":[1,9,17,33,41,49,65,73],"read":105,"stop":1},{"edges":[1,17,25,33,41,49,65,73],"read":106,"stop":1},{"edges":[1,9,25,33,41,49,65,73],"read":107,"stop":1},{"edges":[1,25,41,49,65,73],"read":108,"stop":1},{"edges":[1,9,17,25,41,49,65,73],"read":109,"stop":1},{"edges":[1,17,41,49,65,73],"read":110,"stop":1},{"edges":[1,9,41,49,65,73],"read":111,"stop":1},{"edges":[1,41,65,73],"read":112,"stop":1},{"edges":[1,9,17,41,65,73],"read":113,"stop":1},{"edges":[1,17,25,41,65,73],"read":114,"stop":1},{"edges":[1,9,25,41,65,73],"read":115,"stop":1},{"edges":[1,25,33,41,65,73],"read":116,"stop":1},{"edges":[1,9,17,25,33,41,65,73],"read":117,"stop":1},{"edges":[1,17,33,41,65,73],"read":118,"stop":1},{"edges":[1,9,33,41,65,73],"read":119,"stop":1},{"edges":[1,33,65,73],"read":120,"stop":1},{"edges":[1,9,17,33,65,73],"read":121,"stop":1},{"edges":[1,17,25,33,65,73],"read":122,"stop":1},{"edges":[1,9,25,33,65,73],"read":123,"stop":1},{"edges":[1,25,65,73],"read":124,"stop":1},{"edges":[1,9,17,25,65,73],"read":125,"stop":1},{"edges":[1,17,65,73],"read":126,"stop":1},{"edges":[1,9,65,73],"read":127,"stop":1},{"edges":[1,65],"read":128,"stop":1},{"edges":[1,9,17,65],"read":129,"stop":1},{"edges":[1,17,25,65],"read":130,"stop":1},{"edges":[1,9,25,65],"read":131,"stop":1},{"edges":[1,25,33,65],"read":132,"stop":1},{"edges":[1,9,17,25,33,65],"read":133,"stop":1},{"edges":[1,17,33,65],"read":134,"stop":1},{"edges":[1,9,33,65],"read":135,"stop":1},{"edges":[1,33,41,65],"read":136,"stop":1},{"edges":[1,9,17,33,41,65],"read":137,"stop":1},{"edges":[1,17,25,33,41,65],"read":138,"stop":1},{"edges":[1,9,25,33,41,65],"read":139,"stop":1},{"edges":[1,25,41,65],"read":140,"stop":1},{"edges":[1,9,17,25,41,65],"read":141,"stop":1},{"edges":[1,17,41,65],"read":142,"stop":1},{"edges":[1,9,41,65],"read":143,"stop":1},{"edges":[1,41,49,65],"read":144,"stop":1},{"edges":[1,9,17,41,49,65],"read":145,"stop":1},{"edges":[1,17,25,41,49,65],"read":146,"stop":1},{"edges":[1,9,25,41,49,65],"read":147,"stop":1},{"edges":[1,25,33,41,49,65],"read":148,"stop":1},{"edges":[1,9,17,25,33,41,49,65],"read":149,"stop":1},{"edges":[1,17,33,41,49,65],"read":150,"stop":1},{"edges":[1,9,33,41,49,65],"read":151,"stop":1},{"edges":[1,33,49,65],"read":152,"stop":1},{"edges":[1,9,17,33,49,65],"read":153,"stop":1},{"edges":[1,17,25,33,49,65],"read":154,"stop":1},{"edges":[1,9,25,33,49,65],"read":155,"stop":1},{"edges":[1,25,49,65],"read":156,"stop":1},{"edges":[1,9,17,25,49,65],"read":157,"stop":1},{"edges":[1,17,49,65],"read":158,"stop":1},{"edges":[1,9,49,65],"read":159,"stop":1},{"edges":[1,49,57,65],"read":160,"stop":1},{"edges":[1,9,17,49,57,65],"read":161,"stop":1},{"edges":[1,17,25,49,57,65],"read":162,"stop":1},{"edges":[1,9,25,49,57,65],"read":163,"stop":1},{"edges":[1,25,33,49,57,65],"read":164,"stop":1},{"edges":[1,9,17,25,33,49,57,65],"read":165,"stop":1},{"edges":[1,17,33,49,57,65],"read":166,"stop":1},{"edges":[1,9,33,49,57,65],"read":167,"stop":1},{"edges":[1,33,41,49,57,65],"read":168,"stop":1},{"edges":[1,9,17,33,41,49,57,65],"read":169,"stop":1},{"edges":[1,17,25,33,41,49,57,65],"read":170,"stop":1},{"edges":[1,9,25,33,41,49,57,65],"read":171,"stop":1},{"edges":[1,25,41,49,57,65],"read":172,"stop":1},{"edges":[1,9,17,25,41,49,57,65],"read":173,"stop":1},{"edges":[1,17,41,49,57,65],"read":174,"stop":1},{"edges":[1,9,41,49,57,65],"read":175,"stop":1},{"edges":[1,41,57,65],"read":176,"stop":1},{"edges":[1,9,17,41,57,65],"read":177,"stop":1},{"edges":[1,17,25,41,57,65],"read":178,"stop":1},{"edges":[1,9,25,41,57,65],"read":179,"stop":1},{"edges":[1,25,33,41,57,65],"read":180,"stop":1},{"edges":[1,9,17,25,33,41,57,65],"read":181,"stop":1},{"edges":[1,17,33,41,57,65],"read":182,"stop":1},{"edges":[1,9,33,41,57,65],"read":183,"stop":1},{"edges":[1,33,57,65],"read":184,"stop":1},{"edges":[1,9,17,33,57,65],"read":185,"stop":1},{"edges":[1,17,25,33,57,65],"read":186,"stop":1},{"edges":[1,9,25,33,57,65],"read":187,"stop":1},{"edges":[1,25,57,65],"read":188,"stop":1},{"edges":[1,9,17,25,57,65],"read":189,"stop":1},{"edges":[1,17,57,65],"read":190,"stop":1},{"edges":[1,9,57,65],"read":191,"stop":1},{"edges":[1,57],"read":192,"stop":1},{"edges":[1,9,17,57],"read":193,"stop":1},{"edges":[1,17,25,57],"read":194,"stop":1},{"edges":[1,9,25,57],"read":195,"stop":1},{"edges":[1,25,33,57],"read":196,"stop":1},{"edges":[1,9,17,25,33,57],"read":197,"stop":1},{"edges":[1,17,33,57],"read":198,"stop":1},{"edges":[1,9,33,57],"read":199,"stop":1},{"edges":[1,33,41,57],"read":200,"stop":1},{"edges":[1,9,17,33,41,57],"read":201,"stop":1},{"edges":[1,17,25,33,41,57],"read":202,"stop":1},{"edges":[1,9,25,33,41,57],"read":203,"stop":1},{"edges":[1,25,41,57],"read":204,"stop":1},{"edges":[1,9,17,25,41,57],"read":205,"stop":1},{"edges":[1,17,41,57],"read":206,"stop":1},{"edges":[1,9,41,57],"read":207,"stop":1},{"edges":[1,41,49,57],"read":208,"stop":1},{"edges":[1,9,17,41,49,57],"read":209,"stop":1},{"edges":[1,17,25,41,49,57],"read":210,"stop":1},{"edges":[1,9,25,41,49,57],"read":211,"stop":1},{"edges":[1,25,33,41,49,57],"read":212,"stop":1},{"edges":[1,9,17,25,33,41,49,57],"read":213,"stop":1},{"edges":[1,17,33,41,49,57],"read":214,"stop":1},{"edges":[1,9,33,41,49,57],"read":215,"stop":1},{"edges":[1,33,49,57],"read":216,"stop":1},{"edges":[1,9,17,33,49,57],"read":217,"stop":1},{"edges":[1,17,25,33,49,57],"read":218,"stop":1},{"edges":[1,9,25,33,49,57],"read":219,"stop":1},{"edges":[1,25,49,57],"read":220,"stop":1},{"edges":[1,9,17,25,49,57],"read":221,"stop":1},{"edges":[1,17,49,57],"read":222,"stop":1},{"edges":[1,9,49,57],"read":223,"stop":1},{"edges":[1,49],"read":224,"stop":1},{"edges":[1,9,17,49],"read":225,"stop":1},{"edges":[1,17,25,49],"read":226,"stop":1},{"edges":[1,9,25,49],"read":227,"stop":1},{"edges":[1,25,33,49],"read":228,"stop":1},{"edges":[1,9,17,25,33,49],"read":229,"stop":1},{"edges":[1,17,33,49],"read":230,"stop":1},{"edges":[1,9,33,49],"read":231,"stop":1},{"edges":[1,33,41,49],"read":232,"stop":1},{"edges":[1,9,17,33,41,49],"read":233,"stop":1},{"edges":[1,17,25,33,41,49],"read":234,"stop":1},{"edges":[1,9,25,33,41,49],"read":235,"stop":1},{"edges":[1,25,41,49],"read":236,"stop":1},{"edges":[1,9,17,25,41,49],"read":237,"stop":1},{"edges":[1,17,41,49],"read":238,"stop":1},{"edges":[1,9,41,49],"read":239,"stop":1},{"edges":[1,41],"read":240,"stop":1},{"edges":[1,9,17,41],"read":241,"stop":1},{"edges":[1,17,25,41],"read":242,"stop":1},{"edges":[1,9,25,41],"read":243,"stop":1},{"edges":[1,25,33,41],"read":244,"stop":1},{"edges":[1,9,17,25,33,41],"read":245,"stop":1},{"edges":[1,17,33,41],"read":246,"stop":1},{"edges":[1,9,33,41],"read":247,"stop":1},{"edges":[1,33],"read":248,"stop":1},{"edges":[1,9,17,33],"read":249,"stop":1},{"edges":[1,17,25,33],"read":250,"stop":1},{"edges":[1,9,25,33],"read":251,"stop":1},{"edges":[1,25],"read":252,"stop":1},{"edges":[1,9,17,25],"read":253,"stop":1},{"edges":[1,17],"read":254,"stop":1},{"edges":[1,9],"read":255,"stop":1}]}}};
const fail = m => { root.dataset.err = (root.dataset.err || "") + " | " + m; };
try {
const P = DATA.programs, BR = P.branching.bytes;
const C = { bg: "#1C1920", ink: "#E9E7EC", dim: "#B4AFBB", red: "#FF8095", s1: "#FFAA55", s2: "#FF7AC8", s3: "#C9A0FF", yel: "#FFE45C", band: "#26202E" };
const COL = { branching: C.red, balanced: C.s3, shipped: C.s1 };
const $ = id => root.querySelector("#play-" + id), $$ = s => [...root.querySelectorAll(s)];
const hex = b => "0x" + b.toString(16).toUpperCase().padStart(2, "0");
const printable = b => b > 32 && b < 127;
const esc = s => s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const chr = b => printable(b) ? esc(String.fromCharCode(b)) : b === 32 ? "space" : hex(b);
const name = b => printable(b) ? `<b class="play-k">${chr(b)}</b>` : b === 32 ? "a space" : `byte ${hex(b)}`;
const calm = matchMedia("(prefers-reduced-motion: reduce)");

// ---------------------------------------------------------------- the recording, and what a reader makes of it
function level(edges, t) { let l = 1; for (const e of edges) { if (e <= t) l ^= 1; else break; } return l; }
const lookT = (tpb, k) => Math.floor(1 + tpb * k + tpb / 2);          // k = 1..8 data bits, 9 = stop bit (as make_data.py)
function read(prog, b) {
  const r = P[prog].bytes[b], tpb = P[prog].ticks_per_bit;
  let got = 0;
  for (let k = 0; k < 8; k++) got |= level(r.edges, lookT(tpb, k + 1)) << k;
  return { got, stop: level(r.edges, lookT(tpb, 9)) };
}
const R = {}, BAD = {};
for (const p in P) { R[p] = []; BAD[p] = []; for (let b = 0; b < 256; b++) { const r = read(p, b); R[p].push(r); if (r.got !== b || !r.stop) BAD[p].push(b); } }
const isBad = (p, b) => R[p][b].got !== b || !R[p][b].stop;
// Which bit boundary each recorded edge belongs to, and how far it is from where a steady sender would put it.
function lates(prog, b) {
  const e = P[prog].bytes[b].edges, tpb = P[prog].ticks_per_bit, seq = [0];
  for (let k = 0; k < 8; k++) seq.push(b >> k & 1);
  seq.push(1);
  const out = []; let prev = 1, j = 0;
  seq.forEach((v, i) => { if (v !== prev) { out.push({ tick: e[j], i, late: e[j] - (1 + tpb * i) }); j++; } prev = v; });
  return out;
}
const maxLate = b => Math.max(...lates("branching", b).map(l => l.late));
function distinct(prog) { const s = new Set(); for (const r of P[prog].bytes) for (const e of r.edges) s.add(e); return [...s].sort((a, b) => a - b); }
const TICKS = { branching: distinct("branching"), balanced: distinct("balanced"), shipped: distinct("shipped") };
const TPB = P.branching.ticks_per_bit;
// The rule of step 3 as a calculation: a bit lasts n ticks, a 1 lasts one more, the stop bit starts 2 ticks early.
function model(b, n) {
  const ev = [[1, 0]]; let ones = 0;
  for (let k = 0; k < 8; k++) { const bit = b >> k & 1; ev.push([1 + n * (k + 1) + ones, bit]); ones += bit; }
  ev.push([1 + 9 * n - 2 + ones, 1]);
  const edges = []; let lv = 1;
  for (const [t, v] of ev) if (v !== lv) { edges.push(t); lv = v; }
  let got = 0;
  for (let k = 0; k < 8; k++) got |= level(edges, lookT(n, k + 1)) << k;
  return { edges, got, stop: level(edges, lookT(n, 9)) };
}
const NMIN = 6, NMAX = 32, MBAD = {};
for (let n = NMIN; n <= NMAX; n++) { MBAD[n] = 0; for (let b = 0; b < 256; b++) { const m = model(b, n); if (m.got !== b || !m.stop) MBAD[n]++; } }
let modelOK = true, worst = 0, lateRule = true;
for (let b = 0; b < 256; b++) {
  const m = model(b, TPB), r = BR[b];
  if (m.edges.join() !== r.edges.join() || m.got !== R.branching[b].got || m.stop !== R.branching[b].stop) modelOK = false;
  for (const l of lates("branching", b)) if (l.i >= 1 && l.i <= 8) worst = Math.max(worst, l.late);
  if ((maxLate(b) > Math.floor(TPB / 2)) !== isBad("branching", b)) lateRule = false;
}
let zeroFrom = NMAX + 1;
for (let n = NMAX; n >= NMIN && !MBAD[n]; n--) zeroFrom = n;
const F = {
  bad: BAD.branching.length, silent: BAD.branching.filter(b => R.branching[b].stop).length,
  tpb: TPB, look: Math.floor(TPB / 2),
  t0: BR[2].edges[1] - BR[1].edges[1], t1: BR[1].edges[2] - BR[1].edges[1],
  worst, zeroFrom, balTpb: P.balanced.ticks_per_bit, ticksBr: TICKS.branching.length, ticksSh: TICKS.shipped.length,
};
const OPTS = [0x41, 0x55, 0x6F];      // step 3: three characters, one of which arrives wrong
// Self-check: the page's numbers against the data's own fields and against the text written at build time.
const problems = [];
for (const p in P) {
  if (BAD[p].length !== P[p].misread) problems.push(`${p}: page counts ${BAD[p].length}, data says ${P[p].misread}`);
  for (let b = 0; b < 256; b++) if (R[p][b].got !== P[p].bytes[b].read || R[p][b].stop !== P[p].bytes[b].stop) { problems.push(`${p} ${hex(b)}: read differs from the data`); break; }
}
if (!modelOK) problems.push("the calculation does not match the recording at " + TPB + " ticks per bit");
if (!lateRule) problems.push("the late-edge rule does not explain every misread byte");
if (BAD.balanced.length || BAD.shipped.length) problems.push("balanced or shipped misreads a byte");
if (zeroFrom > NMAX) problems.push("no ticks-per-bit value in range is free of misreads");
if (OPTS.filter(b => isBad("branching", b)).length !== 1) problems.push("the three choices in step 3 do not hold exactly one misread byte");
if ([..."ABC 123"].some(c => isBad("branching", c.charCodeAt(0))) || ![..."Hello"].some(c => isBad("branching", c.charCodeAt(0)))) problems.push("the test messages in step 5 do not pass and fail as the text says");
for (const el of $$("[data-n]")) {
  const v = String(F[el.dataset.n]);
  if (el.textContent !== v) problems.push(`text says ${el.textContent} for ${el.dataset.n}, data says ${v}`);
  el.textContent = v;
}
// The two paths through the bit loop, one entry per line run: [listing line, ticks]. Checked against the recording.
const LIST = [
  ["bitloop:", "", null], ["  out y, 1", "next bit", "out"], ["  jmp !y, zero", "a 0? jump", "tst"],
  ["  set pins, 1 [4]", "high, wait 4", "set"], ["  jmp next", "skip 0 path", "xtr"], ["zero:", "", null],
  ["  set pins, 0 [4]", "low, wait 4", "set"], ["next:", "", null], ["  jmp x--, bitloop", "loop", "cnt"],
];
const PATH = [[[1, 1], [2, 1], [6, 5], [8, 1]], [[1, 1], [2, 1], [3, 5], [4, 1], [8, 1]]];
const plen = p => p.reduce((a, s) => a + s[1], 0);
if (plen(PATH[0]) !== F.t0 || plen(PATH[1]) !== F.t1) problems.push("the listing's tick counts do not match the recording");
if (problems.length) { console.error("Playable self-check failed: " + problems.join("; ")); fail(problems.join("; ")); }
root.dataset.check = problems.length ? "fail" : "ok";

// ---------------------------------------------------------------- drawing: square waves from recorded edges only
const T0 = -3;
function wave(o) {
  const n = o.narrow, W = n ? 360 : 760, L = n ? 46 : 96, RR = W - (n ? 4 : 14), T1 = o.T1 || 85, K = (RR - L) / (T1 - T0);
  const fx = v => +v.toFixed(2), x = t => fx(L + K * (t - T0));
  const fs = n ? 12 : 11, s = [], lab = L - (n ? 5 : 12);
  const text = (tx, ty, str, cls, fill, anchor, size) => `<text x="${tx}" y="${ty}"${cls ? ` class="${cls}"` : ""} fill="${fill}"${anchor ? ` text-anchor="${anchor}"` : ""} font-size="${size || fs}">${str}</text>`;
  const rect = (rx, ry, w, h, fill, stroke, extra) => `<rect x="${fx(rx)}" y="${fx(ry)}" width="${fx(w)}" height="${fx(h)}" fill="${fill}"${stroke ? ` stroke="${stroke}" stroke-width="2"` : ""}${extra || ""}/>`;
  let y = 4, topY = 0, readY = 0;
  if (o.top) { topY = y + 12; y += 20; }
  if (o.late) y += 16;
  const rows = o.rows.map(r => {
    const q = Object.assign({}, r, { edges: P[r.prog].bytes[r.byte].edges, col: COL[r.prog] });
    if (r.tag) { q.tagY = y + 12; y += 26; }
    q.hi = y + 4; q.lo = y + 44; y += 52;
    if (r.smear) { q.sm = y + 2; y += 16; }
    q.end = y;
    return q;
  });
  const first = rows[0], lk = o.looks, tpb = lk ? P[lk.prog].ticks_per_bit : TPB;
  if (lk) { readY = y + 18; y += 26; }
  const axisY = y + 4, H = axisY + 26, cid = `play-clip-${o.id || "x"}-${n ? "n" : "w"}`;
  rows[rows.length - 1].end = axisY;
  if (o.cells) for (let k = 0; k < 10; k += 2) s.push(rect(x(1 + tpb * k), first.hi - 8, x(1 + tpb * (k + 1)) - x(1 + tpb * k), 56, C.band));
  // dashed grid, one stretch per trace so it never runs through a label
  if (o.grid) for (const r of rows) for (const g of o.grid) s.push(`<path d="M${x(g)} ${r.hi - 8}V${r.end}" stroke="${C.dim}" stroke-dasharray="3 4"/>`);
  for (const r of rows) {
    if (r.smear) {
      for (const t of TICKS[r.prog]) if (t <= T1 - 1) s.push(rect(x(t), r.sm, Math.max(2, x(t + 1) - x(t) - 1), 8, r.col));
      s.push(text(lab, r.sm + 9, "ALL", "play-px", C.dim, "end"));
    }
    let d = `M${x(T0)} ${r.hi}`, lv = 1;
    for (const e of r.edges) { lv ^= 1; d += `H${x(e)}V${lv ? r.hi : r.lo}`; }
    s.push(`<path d="${d}H${RR}" fill="none" stroke="${r.col}" stroke-width="3"${o.anim ? ` clip-path="url(#${cid})"` : ""}/>`);
    if (r.left) s.push(text(lab, r.hi + 26, r.left, "play-px", C.dim, "end"));
    if (r.tag) s.push(text(x(T0), r.tagY, n && r.tagN ? r.tagN : r.tag, "play-px", r.col, null, n ? 12 : 13));
    const mid = (r.hi + r.lo) / 2;
    if (r.offgrid) { const g = new Set(o.grid); for (const e of r.edges) if (!g.has(e)) s.push(rect(x(e) - 4, mid - 4, 8, 8, C.red)); }
    if (r.hollow) { const has = new Set(r.edges); for (const g of o.grid) if (!has.has(g)) s.push(rect(x(g) - 5, (level(r.edges, g) ? r.hi : r.lo) - 5, 10, 10, C.bg, r.col)); }
    if (r.late) for (const l of lates(r.prog, r.byte)) if (l.late) {
      s.push(rect(x(l.tick) - 4, mid - 4, 8, 8, C.red));
      s.push(text(x(l.tick), r.hi - 10, (l.late > 0 ? "+" : "-") + Math.abs(l.late), "play-px", C.red, "middle", n ? 12 : 13));
    }
  }
  if (lk) {
    const e = first.edges;
    if (o.top === "sent") s.push(text(lab, topY, "SENT", "play-px", C.dim, "end"));
    if (o.top === "cells") s.push(text(lab, topY, "BIT", "play-px", C.dim, "end"));
    s.push(text(lab, readY, "READ", "play-px", C.dim, "end"));
    if (o.top === "cells" && !n) s.push(text((x(1) + x(1 + tpb)) / 2, topY, "START", "play-px", C.dim, "middle"));
    for (let k = 1; k <= 9; k++) {
      const t = lookT(tpb, k), lx = x(t + 0.5), v = level(e, t), want = k === 9 ? 1 : lk.byte >> (k - 1) & 1;
      if (o.top === "sent") s.push(text(lx, topY, want, "play-px", C.ink, "middle", 13));
      if (o.top === "cells") s.push(text(fx((x(1 + tpb * k) + x(1 + tpb * (k + 1))) / 2), topY, k === 9 ? "STOP" : k - 1, "play-px", C.dim, "middle"));
      if (lk.hl != null && k > lk.hl) continue;
      const cur = lk.hl === k, dimmed = lk.hl != null && !cur, yv = v ? first.hi : first.lo, sz = cur ? 12 : 8;
      s.push(`<g class="play-lk" data-t="${t}"><g${dimmed ? ' opacity=".55"' : ""}><path d="M${lx} ${yv}V${readY - 14}" stroke="${C.yel}" stroke-width="${cur ? 2 : 1}"/>` + rect(lx - sz / 2, yv - sz / 2, sz, sz, C.yel) + "</g>"
        + (v !== want ? rect(lx - 8, readY - 12, 16, 16, C.s2) : "") + text(lx, readY, v, "play-px", v !== want ? "#3A0A26" : C.ink, "middle", 13) + "</g>");
    }
  }
  s.push(`<path d="M${x(T0)} ${axisY}H${RR}" stroke="${C.dim}"/>`);
  const marks = new Set(o.grid || []);
  for (let t = 0; t < T1; t++) s.push(`<path d="M${x(t)} ${axisY}v${marks.has(t) || (!o.grid && t % 8 === 0) ? 6 : 3}" stroke="${C.dim}"/>`);
  const labels = o.grid ? o.grid.filter((g, i) => !n || i % 2 === 0) : Array.from({ length: 11 }, (_, i) => i * (n ? 16 : 8)).filter(t => t < T1);
  for (const t of labels) s.push(text(x(t), axisY + 19, t, "", C.dim, "middle", 12));
  s.push(text(lab, axisY + 19, "TICK", "play-px", C.dim, "end"));
  if (o.anim) s.push(`<clipPath id="${cid}"><rect x="0" y="0" width="${W}" height="${H}"/></clipPath>` + rect(0, 0, 8, 8, C.ink, null, ' class="play-head" style="display:none"'));
  return `<svg class="${n ? "play-n" : "play-w"}" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${esc(o.label || "")}" shape-rendering="crispEdges"`
    + ` data-l="${L}" data-k="${K}" data-w="${W}" data-hi="${first.hi}" data-lo="${first.lo}">${s.join("")}</svg>`;
}
const both = o => wave(Object.assign({}, o, { narrow: false })) + wave(Object.assign({}, o, { narrow: true }));
function bitsOf(b) { let s = ""; for (let k = 0; k < 8; k++) s += b >> k & 1; return s; }
function waveLabel(prog, b) {
  const r = R[prog][b];
  return `The line for byte ${hex(b)}, drawn from the recording. Bits sent, lowest first: ${bitsOf(b)}. Bits read: ${bitsOf(r.got)}. Stop bit read as ${r.stop}.`;
}

// ---------------------------------------------------------------- state
const S = { byte: 0x41, tried: new Set([0x41]), revealed: false, look: 1, t: 0, n: TPB, c: 1, fix: false, guessed: false, b6: 0x37, failed: false,
  test: [..."ABC 123"].map(c => c.charCodeAt(0)), anim: null, run: null };

// ---------------------------------------------------------------- step 1
const chBig = v => `<span class="play-ch${printable(v) ? "" : " play-hx"}">${v === 32 ? "space" : printable(v) ? chr(v) : hex(v)}</span>`;
function resultCards(b, waiting) {
  const r = R.branching[b], miss = isBad("branching", b);
  return `<div class="play-box"><span class="play-lab">You sent</span>${chBig(b)}<p class="play-say">${hex(b)}</p></div>`
    + (waiting ? `<div class="play-box play-wait"><span class="play-lab">The reader got</span><span class="play-ch">&hellip;</span><p class="play-say">reading</p></div>`
      : `<div class="play-box${miss ? " play-miss" : ""}"><span class="play-lab">The reader got</span>${chBig(r.got)}<p class="play-say">${hex(r.got)}, stop bit ${r.stop ? "fine" : "wrong"}</p></div>`);
}
function sayHook(b, nudge) {
  const r = R.branching[b];
  if (!isBad("branching", b)) return `${name(b)} arrived as sent.` + (nudge ? ` Now try a <b class="play-k">7</b>.` : "");
  if (r.got === b) return `The data bits are right, but the stop bit reads low. The reader can tell this byte is broken.`;
  return `You sent ${name(b)}. The reader got ${name(r.got)}. ` + (r.stop ? "The stop bit looks fine, so nothing warns it." : "The stop bit reads low too, so this time the reader can tell.");
}
const hookWave = (b, anim) => both({ id: "w1", anim, rows: [{ prog: "branching", byte: b, left: "LINE" }], looks: { prog: "branching", byte: b }, top: "sent", label: waveLabel("branching", b) });
const map = $("map1");
map.innerHTML = Array.from({ length: 256 }, (_, b) => `<button type="button" data-b="${b}" tabindex="${b === S.byte ? 0 : -1}">${printable(b) ? chr(b) : ""}</button>`).join("");
const tiles = [...map.querySelectorAll("button")];
function tileState(b, shown) {
  const el = tiles[b], bad = isBad("branching", b);
  el.className = (shown ? (bad ? "play-no" : "play-ok") : "") + (b === S.byte ? " play-cur" : "");
  el.setAttribute("aria-label", `${hex(b)}${printable(b) ? ", " + String.fromCharCode(b) : ""}` + (shown ? (bad ? `, misread as ${hex(R.branching[b].got)}` : ", arrives as sent") : ", not tried yet"));
}
map.addEventListener("click", e => { const t = e.target.closest("button"); if (t) setByte(+t.dataset.b, true); });
map.addEventListener("keydown", e => {
  const d = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -16, ArrowDown: 16 }[e.key], i = tiles.indexOf(document.activeElement);
  if (!d || i < 0) return;
  e.preventDefault();
  const j = Math.max(0, Math.min(255, i + d));
  tiles[i].tabIndex = -1; tiles[j].tabIndex = 0; tiles[j].focus();
});
// How far the pulse has travelled, in ticks. Infinity: all of it.
function progress(T) {
  const done = T === Infinity, e = BR[S.byte].edges;
  for (const svg of $("w1").querySelectorAll("svg")) {
    const d = svg.dataset, X = +d.l + d.k * (T - T0), clip = svg.querySelector("clipPath rect"), head = svg.querySelector(".play-head");
    if (clip) clip.setAttribute("width", done ? d.w : Math.max(0, X));
    for (const g of svg.querySelectorAll(".play-lk")) g.style.display = done || +g.dataset.t + 0.5 <= T ? "" : "none";
    if (head) { head.style.display = done ? "none" : ""; if (!done) { head.setAttribute("x", X - 4); head.setAttribute("y", (level(e, Math.floor(T)) ? +d.hi : +d.lo) - 4); } }
  }
}
function hookTiles() {
  const live = S.anim ? S.byte : -1;
  for (let i = 0; i < 256; i++) tileState(i, S.revealed || (S.tried.has(i) && i !== live));
  const found = [...S.tried].filter(v => v !== live && isBad("branching", v)).length;
  $("hunt1").innerHTML = S.revealed
    ? `<span class="play-pix play-bad">${F.bad} of 256</span> arrive wrong. You found ${found} of them yourself.`
    : `You have sent ${S.tried.size} of 256 bytes. <span class="play-pix ${found ? "play-bad" : ""}">${found}</span> arrived wrong.`;
  const rv = $("reveal"); rv.textContent = S.revealed ? "Hide the ones not tried" : "Show all 256"; rv.setAttribute("aria-pressed", S.revealed);
  $("seven").classList.toggle("play-nudge", !found && !S.anim && !S.tried.has(0x37));
}
function landHook(struck) {
  if (S.anim) { cancelAnimationFrame(S.anim.raf); S.anim = null; }
  const b = S.byte, found = [...S.tried].some(v => isBad("branching", v));
  progress(Infinity);
  $("res1").innerHTML = resultCards(b);
  if (struck && isBad("branching", b)) $("res1").lastElementChild.classList.add("play-strike");
  $("say1").innerHTML = sayHook(b, !found);
  hookTiles();
}
function renderHook(animate) {
  if (S.anim) { cancelAnimationFrame(S.anim.raf); S.anim = null; }
  const b = S.byte;
  $("w1").innerHTML = hookWave(b, true);
  if (!animate || calm.matches) return landHook(false);
  $("res1").innerHTML = resultCards(b, true);
  $("say1").innerHTML = `Sending ${name(b)} down the wire.`;
  const a = S.anim = { start: 0, raf: 0 }, DUR = 1500;
  hookTiles(); progress(T0);
  const frame = now => {
    if (S.anim !== a) return;
    if (!a.start) a.start = now;
    const f = (now - a.start) / DUR;
    if (f >= 1) return landHook(true);
    progress(T0 + f * (85 - T0));
    a.raf = requestAnimationFrame(frame);
  };
  a.raf = requestAnimationFrame(frame);
}
$("w1").addEventListener("click", () => { if (S.anim) landHook(true); });
$("w1").closest(".play-fig").addEventListener("keydown", e => { if (e.key === "Escape" && S.anim) landHook(true); });

// ---------------------------------------------------------------- step 2
function renderLooks() {
  const b = S.byte, k = S.look, t = lookT(TPB, k), v = level(BR[b].edges, t), want = k === 9 ? 1 : b >> (k - 1) & 1;
  $("w2").innerHTML = both({ rows: [{ prog: "branching", byte: b, left: "LINE" }], looks: { prog: "branching", byte: b, hl: k }, top: "cells", cells: true,
    label: `${waveLabel("branching", b)} Look ${k} of 9 is shown.` });
  let say = `<span class="play-pix" style="color:var(--p-yel)">Look ${k} of 9</span> lands in tick ${t}. The line is ${v ? "high" : "low"}, `;
  if (k === 9) say += v ? "as a stop bit should be. The reader accepts the byte." : "but a stop bit should be high. The reader rejects the byte.";
  else say += `so the reader writes a ${v} for bit ${k - 1}.` + (v !== want ? ` <span class="play-bad">The sender meant a ${want}.</span>` : "");
  $("say2").innerHTML = say;
  $("lookPrev").disabled = k <= 1; $("lookNext").disabled = k >= 9;
}

// ---------------------------------------------------------------- step 3
function listing(el, lines) { el.innerHTML = lines.map(l => `<span class="play-ln${l.cls ? " " + l.cls : ""}">${l.mk ? `<span class="play-mk">${l.mk}</span>` : ""}${esc(l.code.padEnd(l.pad || 21))}${l.cm && l.code.length >= (l.pad || 21) ? " " : ""}${l.cm ? `<span class="play-cm">; ${esc(l.cm)}</span>` : ""}</span>`).join(""); }
function stepAt(path, t) { let a = 0; for (const s of path) { if (t <= a + s[1]) return { line: s[0], k: t - a, of: s[1] }; a += s[1]; } return null; }
function renderSteps() {
  const t = S.t, hot = {};
  [0, 1].forEach(w => {
    const path = PATH[w], len = plen(path), cells = [];
    for (let i = 1; i <= 9; i++) {
      const st = stepAt(path, i);
      cells.push(st && i <= t ? `<i class="play-i-${LIST[st.line][2]}">${i}</i>` : !st && t >= i ? `<i class="play-next">next</i>` : st ? `<i></i>` : `<i class="play-none"></i>`);
    }
    $("slots" + w).innerHTML = cells.join("");
    const now = stepAt(path, t);
    $("cnt" + w).textContent = t >= len ? `${len} ticks` : `${t} so far`;
    $("ins" + w).textContent = t === 0 ? "Not started." : now ? LIST[now.line][0].trim() + (now.of > 1 ? (now.k === 1 ? ": the pin changes" : `: waiting, ${now.k - 1} of ${now.of - 1}`) : "") : "Done. Already sending the next bit.";
    if (now && t > 0) (hot[now.line] = hot[now.line] || []).push(w);
  });
  listing($("list3"), LIST.map((l, i) => ({ code: l[0], cm: l[1], cls: hot[i] ? "play-hot" : "", pad: 18,
    mk: (l[2] ? `<b class="play-i-${l[2]}"></b>` : "") + (hot[i] || []).map(w => `<b style="background:var(--p-text)">${w}</b>`).join("") })));
  $("stepBtn").disabled = t >= 9;
}
function renderLate() {
  const b = S.byte, mx = maxLate(b), bad = isBad("branching", b), g = S.guessed;
  $("guess").innerHTML = OPTS.map(v => `<button type="button" class="play-opt${g ? (isBad("branching", v) ? " play-miss" : " play-ok") + (v === b ? " play-sel" : "") : ""}" data-g="${v}" aria-label="${chr(v)}, bits in the order sent: ${bitsOf(v).split("").join(" ")}${g ? (isBad("branching", v) ? ", arrives wrong" : ", arrives fine") : ""}"><b>${chr(v)}</b><small>${bitsOf(v)}</small></button>`).join("");
  $("q3").textContent = g ? "Under each character are its bits, in the order sent." : "One of these three arrives wrong. Which would you pick? Under each are its bits, in the order sent.";
  $("noguess").hidden = g; $("late").hidden = !g;
  if (!g) return;
  $("w3").innerHTML = both({ rows: [{ prog: "branching", byte: b, left: "LINE", late: true }], late: true, looks: { prog: "branching", byte: b }, top: "sent",
    grid: Array.from({ length: 10 }, (_, i) => 1 + TPB * i), label: waveLabel("branching", b) + ` Latest edge: ${mx} ticks late.` });
  $("say3").innerHTML = mx <= 0 ? `${name(b)} arrives fine. None of its edges is late.`
    : `${name(b)} arrives ${bad ? '<span class="play-bad">wrong</span>' : "fine"}. Its latest edge is <span class="play-pix" style="color:var(--p-red)">${mx} tick${mx === 1 ? "" : "s"}</span> late. ${bad ? "That is past" : "That is in time for"} the reader's look, ${F.look} ticks in.`;
}

// ---------------------------------------------------------------- step 4
function renderModel() {
  const n = S.n, bad = MBAD[n], look = Math.floor(n / 2), c = S.c;
  $("oN").textContent = n;
  $("big4").textContent = `${bad} of 256`; $("big4").className = "play-big " + (bad ? "play-bad" : "play-good");
  $("say4").textContent = look < F.worst ? `The reader looks ${look} ticks in. The worst edge is ${F.worst} late.` : `The reader looks ${look} ticks in. No edge is that late.`;
  const cell = $("cell4"), cl = $("cell4l");
  cell.style.gridTemplateColumns = cl.style.gridTemplateColumns = `repeat(${n},1fr)`;
  cell.innerHTML = Array.from({ length: n }, (_, i) => `<i class="${i < F.worst ? "play-old" : ""}${i === look ? " play-look" : ""}"></i>`).join("");
  cl.innerHTML = `<span style="grid-column:${Math.max(1, look)}/span 3;text-align:center">LOOK</span>`;
  const mx = Math.max(...Object.values(MBAD));
  $("bars4").innerHTML = Object.keys(MBAD).map(k => `<i class="${MBAD[k] ? "" : "play-z"}${+k === n ? " play-on" : ""}" style="height:${Math.max(3, 100 * MBAD[k] / mx)}%" title="${k} ticks per bit: ${MBAD[k]}"></i>`).join("");
  $("bars4").setAttribute("aria-label", "Bytes misread by calculation, for each ticks-per-bit value: " + Object.keys(MBAD).map(k => `${k}: ${MBAD[k]}`).join(", "));
  $("oC").textContent = c;
  $("c1").textContent = `${n * c} cycles`; $("c2").textContent = `${F.worst * c} cycles`;
  $("c3").textContent = `${bad} of 256`; $("c3").className = "play-big " + (bad ? "play-bad" : "play-good");
}

// ---------------------------------------------------------------- step 5
function renderFix() {
  const prog = S.fix ? "balanced" : "branching", b = S.byte, tpb = P[prog].ticks_per_bit, n = BAD[prog].length;
  $("fix").setAttribute("aria-pressed", S.fix);
  listing($("list5"), LIST.map((l, i) => ({ code: i === 6 && S.fix ? "  set pins, 0 [5]" : l[0], cm: i === 6 && S.fix ? "low, wait 5" : l[1], cls: i === 6 && S.fix ? "play-chg" : "", pad: 18, mk: l[2] ? `<b class="play-i-${l[2]}"></b>` : "" })));
  $("big5").textContent = `${n} of 256`; $("big5").className = "play-big " + (n ? "play-bad" : "play-good");
  $("say5").innerHTML = `${name(b)} arrives as ${name(R[prog][b].got)}. ${S.fix ? `Every bit lasts ${tpb} ticks.` : `A bit lasts ${F.t0} or ${F.t1} ticks.`}`;
  $("w5").innerHTML = both({ rows: [{ prog, byte: b, left: "LINE" }], looks: { prog, byte: b }, top: "sent", T1: 93,
    grid: S.fix ? TICKS.balanced : Array.from({ length: 10 }, (_, i) => 1 + TPB * i), label: waveLabel(prog, b) });
}
function renderTest() {
  const t = S.test, wrong = t.filter(b => isBad("branching", b)).length, f = v => v === 32 ? "&nbsp;" : printable(v) ? chr(v) : hex(v).slice(2);
  if (wrong) S.failed = true;
  $("tiles5").innerHTML = t.map(b => `<span class="${isBad("branching", b) ? "play-no" : ""}"><b>${f(b)}</b><em>${f(R.branching[b].got)}</em></span>`).join("");
  $("verdict").innerHTML = `<span class="play-lab">Test result</span>` + (!t.length ? `<span class="play-big">No bytes</span><p class="play-say">Type a message to send.</p>`
    : wrong ? `<span class="play-big play-bad">Failed</span><p class="play-say">${wrong} of ${t.length} bytes arrive wrong. This message happens to hold one the sender breaks.</p>`
      : `<span class="play-big play-good">Passed</span><p class="play-say">Every byte arrived right. The sender still gets ${F.bad} bytes wrong.${S.failed ? "" : " Now send Hello."}</p>`);
  $("hello").classList.toggle("play-nudge", !S.failed && !!t.length && !wrong);
}

// ---------------------------------------------------------------- step 6
function renderEdges() {
  const b = S.b6, g = new Set(TICKS.shipped), sh = P.shipped.bytes[b].edges;
  const off = BR[b].edges.filter(e => !g.has(e)).length, offS = sh.filter(e => !g.has(e)).length, gone = TICKS.shipped.length - sh.length;
  $("rB").value = b;
  $("oB").innerHTML = `${hex(b)} ` + (printable(b) ? `<b class="play-k" style="text-transform:none">${chr(b)}</b>` : b === 32 ? "space" : "not a printable character");
  $("w6").innerHTML = both({ grid: TICKS.shipped, rows: [
    { prog: "branching", byte: b, tag: `BRANCHES ON EACH BIT: ${off} EDGE${off === 1 ? "" : "S"} OFF THE LINES`, tagN: `BRANCHING: ${off} OFF THE LINES`, offgrid: true, smear: true, left: "LINE" },
    { prog: "shipped", byte: b, tag: `CHRONIUM UART_TX: ${gone} ABSENT, ${offS} MOVED`, tagN: `CHRONIUM: ${gone} ABSENT, ${offS} MOVED`, hollow: true, smear: true, left: "LINE" }],
    label: `Byte ${hex(b)} sent by both programs, drawn from the recording. The branching sender puts ${off} edges off the ticks Chronium's program uses. Chronium's program puts ${offS} off them and leaves ${gone} out.` });
  $("run").textContent = calm.matches ? "Next byte" : S.run ? "Stop" : "Play all bytes";
}
function stopRun() { if (S.run) { clearInterval(S.run); S.run = null; renderEdges(); } }
$("run").addEventListener("click", () => {
  if (calm.matches) { stopRun(); S.b6 = (S.b6 + 37) % 256; return renderEdges(); }   // reduced motion: one jump a press
  if (S.run) return stopRun();
  if (S.b6 >= 255) S.b6 = 0;
  S.run = setInterval(() => { if (S.b6 >= 255) return stopRun(); S.b6++; renderEdges(); }, 45);
  renderEdges();
});
$("rB").addEventListener("input", e => { stopRun(); S.b6 = +e.target.value; renderEdges(); });
listing($("list6"), [
  { code: "  pull", cm: "wait for a byte" }, { code: "  set pins, 0 [7]", cm: "start bit" }, { code: "bitloop:" },
  { code: "  out pins, 1", cm: "bit to the pin", cls: "play-chg" }, { code: "  jmp x--, bitloop [6]", cm: "count bits" },
  { code: "  set pins, 1 [5]", cm: "stop bit" }, { code: "  set x, 7" }].map(l => Object.assign({ pad: 23 }, l)));

// ---------------------------------------------------------------- one byte shared by steps 1, 2, 3 and 5
function renderRest() {
  renderLooks(); renderLate(); renderFix();
  for (const el of $$(".play-byte")) if (el !== document.activeElement || el.value !== "") el.value = printable(S.byte) ? String.fromCharCode(S.byte) : "";
}
function setByte(b, animate) {
  if (!(b >= 0 && b < 256)) return;
  S.byte = b; S.tried.add(b);
  const k = isBad("branching", b) ? [1, 2, 3, 4, 5, 6, 7, 8, 9].find(k => level(BR[b].edges, lookT(TPB, k)) !== (k === 9 ? 1 : b >> (k - 1) & 1)) : 0;
  if (k) S.look = k;
  renderHook(animate); renderRest();
}
for (const el of $$(".play-byte")) {
  el.addEventListener("focus", () => el.select());
  el.addEventListener("input", () => { const v = el.value; if (!v) return; const c = v.codePointAt(v.length - 1); el.value = v.slice(-1); if (c < 256) setByte(c, el.id === "play-in1"); });
}
for (const el of $$(".play-chip[data-b]")) el.addEventListener("click", () => {
  let b = el.dataset.b;
  if (b === "rnd") { do { b = 33 + Math.floor(Math.random() * 94); } while (b === S.byte); }
  setByte(+b, !!el.closest("#play-1"));
});
$("reveal").addEventListener("click", () => { S.revealed = !S.revealed; hookTiles(); });
$("lookPrev").addEventListener("click", () => { S.look = Math.max(1, S.look - 1); renderLooks(); });
$("lookNext").addEventListener("click", () => { S.look = Math.min(9, S.look + 1); renderLooks(); });
$("stepBtn").addEventListener("click", () => { S.t = Math.min(9, S.t + 1); renderSteps(); if (S.t >= 9) $("stepReset").focus(); });
$("stepReset").addEventListener("click", () => { S.t = 0; renderSteps(); $("stepBtn").focus(); });
$("guess").addEventListener("click", e => { const t = e.target.closest("button"); if (!t) return; const b = +t.dataset.g; S.guessed = true; setByte(b); const again = $("guess").querySelector(`[data-g="${b}"]`); if (again) again.focus(); });
$("noguess").addEventListener("click", () => { S.guessed = true; setByte(OPTS.find(b => isBad("branching", b))); $("guess").querySelector(".play-sel").focus(); });
$("rN").addEventListener("input", e => { S.n = +e.target.value; renderModel(); });
$("rC").addEventListener("input", e => { S.c = +e.target.value; renderModel(); });
$("fix").addEventListener("click", () => { S.fix = !S.fix; renderFix(); });
$("tst").addEventListener("input", e => { S.test = [...e.target.value].map(c => c.codePointAt(0)).filter(c => c < 256); renderTest(); });
for (const el of $$(".play-chip[data-t]")) el.addEventListener("click", () => {
  const t = el.dataset.t;
  if (t === "hex") { S.test = [0x00, 0xFF, 0x55, 0xAA]; $("tst").value = ""; }
  else { S.test = [...t].map(c => c.charCodeAt(0)); $("tst").value = t; }
  renderTest();
});
calm.addEventListener && calm.addEventListener("change", () => { stopRun(); renderEdges(); if (S.anim) landHook(false); });

// A link to a step inside the folded part opens the fold first.
const more = root.querySelector("details.play-more");
function openFor(hash, scroll) {
  if (!/^#play-[\w-]+$/.test(hash || "")) return;
  const el = root.querySelector(hash);
  if (!el) return;
  for (let d = el.closest("details"); d; d = d.parentElement && d.parentElement.closest("details")) d.open = true;
  if (scroll) el.scrollIntoView();
}
addEventListener("hashchange", () => openFor(location.hash, true));
document.addEventListener("click", e => { const a = e.target.closest && e.target.closest('a[href^="#play-"]'); if (a) openFor(a.getAttribute("href"), false); });
// optional step links outside the section (the standalone draft's top bar)
const nav = [...document.querySelectorAll("[data-play-nav] a[href^='#play-']")];
if (nav.length && "IntersectionObserver" in window) {
  const io = new IntersectionObserver(es => { for (const e of es) if (e.isIntersecting) nav.forEach(a => a.classList.toggle("on", a.getAttribute("href") === "#" + e.target.id)); }, { rootMargin: "-45% 0px -50% 0px" });
  $$(".play-step").forEach(s => io.observe(s));
}

root.classList.add("play-js");
renderRest(); renderSteps(); renderModel(); renderTest(); renderEdges();
const r0 = root.getBoundingClientRect();
renderHook(r0.top < innerHeight && r0.bottom > 0 && !location.hash);       // the first byte travels once, if the toy is on screen
openFor(location.hash, true);

// For the build and for checks (a property of the section, not a global): the still of step 1 shown without JavaScript.
root.playTest = { S, F, setByte, problems, MBAD,
  still() {
    const b = 0x37;
    return `<div class="play-fig">${hookWave(b, false)}<div class="play-cards">${resultCards(b)}</div><p class="play-cap play-on">${sayHook(b)}</p>`
      + `<div class="play-hunt"><div class="play-side"><p class="play-say" style="color:var(--p-text)"><span class="play-pix play-bad">${F.bad} of 256</span> bytes arrive wrong.</p>`
      + `<p class="play-legend"><span><i style="background:var(--p-ok)"></i>arrived as sent</span><span><i style="background:var(--p-fail)"></i>misread</span></p></div>`
      + `<div class="play-map" role="img" aria-label="All 256 bytes: ${F.bad} misread.">` + Array.from({ length: 256 }, (_, i) => `<span class="${isBad("branching", i) ? "play-no" : "play-ok"}">${printable(i) ? chr(i) : ""}</span>`).join("") + `</div></div></div>`;
  } };
} catch (e) { fail(e.message); throw e; }
})();
