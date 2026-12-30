(function(){
"use strict";
function $(i){return document.getElementById(i)}
function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e}
function link(href,txt,cls){var a=el("a",cls,txt);a.href=href;return a}

/* Anonyme Statistik ohne Cookies, nur wenn ein Zähler eingetragen ist. Eingaben werden nie mitgeschickt */
function zaehle(pfad,ereignis){var c=document.documentElement.dataset.zaehler;if(!c||navigator.webdriver&&!window.ZAEHLTEST||location.hostname==="localhost"&&!window.ZAEHLTEST)return;
  var q="p="+encodeURIComponent(pfad)+"&t="+encodeURIComponent(ereignis?"":document.title)+(ereignis?"&e=true":"&r="+encodeURIComponent(document.referrer))+"&s="+screen.width+","+screen.height+","+(window.devicePixelRatio||1)+"&rnd="+Math.random().toString(36).slice(2,8);
  try{navigator.sendBeacon("https://"+c+".goatcounter.com/count?"+q)}catch(f){}}
zaehle(location.pathname);

/* Suche nach Name oder PLZ */
var ALLE=[],WURZEL=document.documentElement.dataset.wurzel,geladen;
/* Die Liste aller Gemeinden kommt erst, wenn jemand sucht */
function skript(datei){return new Promise(function(ok,fehler){var s=el("script");s.src=WURZEL+datei;s.onload=ok;s.onerror=fehler;document.head.appendChild(s)})}
function lade(){return geladen=geladen||skript("gemeinden.js").then(function(){ALLE=window.GEMEINDEN},function(f){geladen=null;throw f})}
$("gsuche").addEventListener("focus",function(){lade().catch(function(){})});
/* Vorschläge ab dem ersten Zeichen, höchstens zwölf */
/* Suche ohne Akzente und mit den deutschen Ortsnamen der Westschweiz */
var DEUTSCH={genf:"geneve",neuenburg:"neuchatel",freiburg:"fribourg",sitten:"sion",siders:"sierre",martinach:"martigny",delsberg:"delemont",pruntrut:"porrentruy",biel:"biel/bienne",bienne:"biel/bienne",peterlingen:"payerne",neuenstadt:"la neuveville",wiflisburg:"avenches"};
function glatt(t){t=t.trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");return t}
function treffer(v){var d=Object.keys(DEUTSCH).filter(function(k){return k.indexOf(v)===0}).map(function(k){return DEUTSCH[k]});
  return ALLE.filter(function(g){var n=glatt(g[0]);return n.indexOf(v)===0||d.indexOf(n)>=0||g[2].some(function(p){return p.indexOf(v)===0})})}
function vorschlagen(feld,liste){feld.addEventListener("input",function(){var roh=feld.value.trim(),v=glatt(roh);lade().then(function(){liste.textContent="";
  if(v)treffer(v).slice(0,12).forEach(function(g){var o=el("option"),plz=g[2].filter(function(p){return p.indexOf(v)===0})[0];o.value=g[0];
    if(plz)o.label=plz+" "+g[0];else if(glatt(g[0]).indexOf(v)!==0)o.label=roh+": "+g[0];liste.appendChild(o)})},function(){})})}
vorschlagen($("gsuche"),$("gliste"));
function finde(v){v=glatt(v);if(!v)return [];v=DEUTSCH[v]||v;
  var h=ALLE.filter(function(g){var n=glatt(g[0]);return n===v||n.replace(/ \([a-z]{2}\)$/,"")===v||g[2].indexOf(v)>=0});
  return h.length?h:ALLE.filter(function(g){return glatt(g[0]).indexOf(v)===0})}
$("findform").addEventListener("submit",function(e){e.preventDefault();lade().then(function(){var h=finde($("gsuche").value),m=$("findmsg");
  if(h.length===1){location.href=WURZEL+h[0][1]+"/";return}
  m.textContent=h.length?"Mehrere Treffer: ":"Keine Gemeinde mit diesem Namen oder dieser PLZ gefunden.";
  h.forEach(function(g,i){if(i)m.appendChild(document.createTextNode(", "));m.appendChild(link(WURZEL+g[1]+"/",g[0]))});m.hidden=false},
  function(){var m=$("findmsg");m.textContent="Die Suche konnte nicht geladen werden. Bitte versuche es nochmals.";m.hidden=false})});

/* Karte: Die Gemeinde unter dem Zeiger liegt vergrössert obenauf, samt Namen */
document.querySelectorAll(".map svg").forEach(function(svg){
  var NS="http://www.w3.org/2000/svg",lupe=document.createElementNS(NS,"g"),b=svg.viewBox.baseVal;lupe.setAttribute("class","lupe");svg.appendChild(lupe);
  function zeig(a){lupe.textContent="";if(!a)return;var p=a.querySelector("path"),k=p.getBBox(),px=b.width/svg.clientWidth,
      f=Math.min(3,Math.max(1.15,90*px/Math.max(k.width,k.height))),mx=k.x+k.width/2,my=k.y+k.height/2,
      grenz=function(m,h,von,max){return h*2>max?von+max/2:Math.min(von+max-h,Math.max(von+h,m))},
      x=grenz(mx,k.width*f/2+3*px,b.x,b.width),y=grenz(my,k.height*f/2+3*px,b.y,b.height),c=p.cloneNode(false),t=document.createElementNS(NS,"text");
    c.setAttribute("style","--von:translate("+mx+"px,"+my+"px) scale(1) translate("+-mx+"px,"+-my+"px);--nach:translate("+x+"px,"+y+"px) scale("+f+") translate("+-mx+"px,"+-my+"px)");
    t.textContent=a.getAttribute("aria-label");t.setAttribute("font-size",20*px);t.setAttribute("stroke-width",5*px);lupe.appendChild(c);lupe.appendChild(t);
    t.setAttribute("y",y);t.setAttribute("x",grenz(x,t.getComputedTextLength()/2+4*px,b.x,b.width))}
  svg.addEventListener("pointerover",function(e){if(e.pointerType!=="touch"&&!svg.classList.contains("zieht"))zeig(e.target.closest("a"))});svg.addEventListener("pointerleave",function(){zeig()});
  svg.addEventListener("focusin",function(e){zeig(e.target.closest("a"))});svg.addEventListener("focusout",function(){zeig()});
  if(svg.parentNode.classList.contains("kanton"))zoomen(svg,zeig)});

/* Kantonskarte: zoomen mit Knöpfen, Doppelklick, Mausrad oder zwei Fingern, verschieben durch Ziehen */
function zoomen(svg,zeig){
  var b=svg.viewBox.baseVal,W=b.width,H=b.height,z=1,X=0,Y=0,finger={},start,gezogen=false,maus=false,leiste=el("div","zoom"),namen=[].map.call(svg.querySelectorAll("text[data-l]"),function(t){return {t:t,da:null,l:t.dataset.l.split(";").map(function(x){x=x.split(",");return {s:+x[0],x:x[1],y:x[2],z:x.slice(3).join(",").split("|")}})}});
  function knopf(t,sag,tu){var k=el("button",null,t);k.type="button";k.setAttribute("aria-label",sag);k.title=sag;k.addEventListener("click",tu);leiste.appendChild(k);return k}
  /* Die Karte darf ein Stück über den Rand hinaus geschoben werden, aber nie ganz weg */
  function rand(v,g){return Math.min(g-g/z*.6,Math.max(-g/z*.4,v))}
  function stell(nz,x,y){z=Math.min(12,Math.max(1,nz));X=rand(x,W);Y=rand(y,H);
    svg.setAttribute("viewBox",X+" "+Y+" "+W/z+" "+H/z);svg.classList.toggle("nah",z>1);klein.disabled=z===1;alles.disabled=z===1&&!X&&!Y;gross.disabled=z===12;zeig();schrift()}
  function schrift(){var m=svg.clientWidth/W*z;if(!m)return;svg.style.fontSize=Math.min(16,Math.max(11,9.3+1.7*m))/m+"px";
    namen.forEach(function(n){var w=n.l.filter(function(x){return x.s<=m}).pop();if(n.da===w)return;n.da=w;n.t.textContent="";if(!w)return;n.t.setAttribute("x",w.x);n.t.setAttribute("y",w.y);
      if(w.z.length===1)n.t.textContent=w.z[0];else w.z.forEach(function(z,i){var s=document.createElementNS("http://www.w3.org/2000/svg","tspan");s.setAttribute("x",w.x);s.setAttribute("dy",(i?1:-(w.z.length-1)/2)+"em");s.textContent=z;n.t.appendChild(s)})})}
  /* um einen festen Punkt der Karte zoomen, px und py als Anteil der sichtbaren Fläche */
  function um(f,px,py){var nz=Math.min(12,Math.max(1,z*f));if(nz===1)stell(1,0,0);else stell(nz,X+px*W/z-px*W/nz,Y+py*H/z-py*H/nz)}
  function anteil(e){var r=svg.getBoundingClientRect();return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height]}
  var gross=knopf("+","Näher zoomen",function(){um(1.7,.5,.5)}),klein=knopf("−","Weiter weg",function(){um(1/1.7,.5,.5)}),alles=knopf("⤢","Ganzer Kanton",function(){stell(1,0,0)});
  svg.parentNode.appendChild(leiste);
  /* Über der Karte zoomt das Mausrad. Ist sie schon ganz zu sehen, scrollt Herauszoomen die Seite */
  svg.addEventListener("wheel",function(e){if(z===1&&e.deltaY>0)return;e.preventDefault();var p=anteil(e);um(Math.pow(1.0025,-e.deltaY*(e.deltaMode?30:1)),p[0],p[1])},{passive:false});
  svg.addEventListener("dblclick",function(e){e.preventDefault();var p=anteil(e);um(1.7,p[0],p[1])});
  svg.addEventListener("dragstart",function(e){e.preventDefault()});
  function merk(){var l=Object.keys(finger).map(function(k){return finger[k]});start=l.length?{l:l.map(function(p){return p.slice()}),X:X,Y:Y,z:z}:null}
  svg.addEventListener("pointerdown",function(e){if(e.button)return;maus=e.pointerType!=="touch";finger[e.pointerId]=anteil(e);if(Object.keys(finger).length===1)gezogen=false;merk()});
  addEventListener("pointermove",function(e){if(!finger[e.pointerId])return;finger[e.pointerId]=anteil(e);
    var l=Object.keys(finger).map(function(k){return finger[k]}),s=start,w=svg.clientWidth;
    if(l.length>1){gezogen=true;var d=function(q){return Math.hypot((q[0][0]-q[1][0])*W,(q[0][1]-q[1][1])*H)},c=function(q,i){return (q[0][i]+q[1][i])/2},
        nz=Math.min(12,Math.max(1,s.z*d(l)/Math.max(1,d(s.l))));
      stell(nz,s.X+c(s.l,0)*W/s.z-c(l,0)*W/nz,s.Y+c(s.l,1)*H/s.z-c(l,1)*H/nz)}
    else if((z>1||maus)&&(gezogen||Math.hypot((l[0][0]-s.l[0][0])*w,(l[0][1]-s.l[0][1])*w*H/W)>6)){
      gezogen=true;svg.classList.add("zieht");e.preventDefault();stell(z,s.X-(l[0][0]-s.l[0][0])*W/z,s.Y-(l[0][1]-s.l[0][1])*H/z)}});
  ["pointerup","pointercancel"].forEach(function(n){addEventListener(n,function(e){if(!finger[e.pointerId])return;delete finger[e.pointerId];svg.classList.remove("zieht");merk()})});
  /* Zwei Finger gehören immer der Karte, ein Finger nur, wenn sie vergrössert ist */
  svg.addEventListener("touchmove",function(e){if(e.touches.length>1)e.preventDefault()},{passive:false});
  svg.addEventListener("click",function(e){if(gezogen){e.preventDefault();gezogen=false}},true);
  svg.addEventListener("focusin",function(e){var a=e.target.closest("a");if(!a||z===1||!a.matches(":focus-visible"))return;var k=a.getBBox();
    stell(z,k.x+k.width/2-W/z/2,k.y+k.height/2-H/z/2);zeig(a)});
  addEventListener("resize",schrift);stell(1,0,0)}

/* Vergangene Anlässe ausblenden */
var jetzt=new Date(),heute=jetzt.getFullYear()+"-"+("0"+(jetzt.getMonth()+1)).slice(-2)+"-"+("0"+jetzt.getDate()).slice(-2);
document.querySelectorAll("[data-datum]").forEach(function(e){if(e.dataset.datum<heute)e.hidden=true});
var an=$("anlaesse");if(an&&!an.querySelector("[data-datum]:not([hidden])"))an.hidden=true;

if(!$("seitendaten"))return;
var G=JSON.parse($("seitendaten").textContent);

/* Reiter */
var gezaehlt={},TABS=["ueberblick","strom","wohnkosten","handwerker","foerdergelder"];
function route(){var h=location.hash.slice(1);if(TABS.indexOf(h)<0)h="ueberblick";
  document.querySelectorAll(".view").forEach(function(v){v.classList.toggle("on",v.dataset.tab===h)});
  document.querySelectorAll("nav.tabs a").forEach(function(a){if(a.getAttribute("href")==="#"+h)a.setAttribute("aria-current","true");else a.removeAttribute("aria-current")});if(h==="wohnkosten")wohnkosten();if(h!=="ueberblick"&&!gezaehlt[h]){gezaehlt[h]=true;zaehle("reiter/"+h+"/"+G.kanton,true)}}
addEventListener("hashchange",function(){route();scrollTo(0,0)});

/* Stromrechner */
function chf(n){return "CHF "+Math.round(n).toLocaleString("de-CH")}
/* Jahreskosten: zwischen den Haushaltsprofilen linear, darüber zum Preis des grössten Profils */
function kosten(preise,k){var x=G.kwh,n=x.length-1,c=x.map(function(v,i){return v*preise[i]/100});
  if(k<=0)return 0;if(k>=x[n])return k*preise[n]/100;
  var i=1;while(i<n&&k>x[i])i++;return c[i-1]+(c[i]-c[i-1])*(k-x[i-1])/(x[i]-x[i-1])}
var netz=$("netz");
function rechne(){var k=Number($("kwh").value)||0,c=kosten(G.netze[netz?netz.value:0],k),d=kosten(G.schweiz,k)-c;
  $("cost").textContent=chf(c);$("month").textContent=chf(c/12);$("diff").textContent=(d>=0?"− ":"+ ")+chf(Math.abs(d));
  document.querySelectorAll(".presets button").forEach(function(b){b.setAttribute("aria-pressed",String(Number(b.dataset.kwh)===k))})}
document.querySelectorAll(".presets button").forEach(function(b){b.addEventListener("click",function(){$("kwh").value=b.dataset.kwh;rechne()})});
$("kwh").addEventListener("input",rechne);if(netz)netz.addEventListener("change",rechne);rechne();

/* Wohnkosten: heutiger Wohnort gegen diese Gemeinde */
var wohnBereit;
function wohnkosten(){if(wohnBereit)return;wohnBereit=true;
  var D,T,STEUER={},ZEILEN=["Wohnen","Krankenkasse","Strom","Steuern"],A={box:$("w-a")},B={box:$("w-b"),slug:G.slug};
  /* Zahlen so lesen, wie man sie schreibt: 1’600, 1'600, 1 600 oder 1,5 */
  var n=function(f){return Math.max(0,parseFloat(f.value.replace(/[^\d.,]/g,"").replace(/,/g,"."))||0)},schoen=function(w){return String(Math.round(w)).replace(/\B(?=(\d{3})+$)/g,"’")};
  /* Felder mit Vorschlag: Der Vorschlag gilt, bis jemand selbst etwas einträgt. Wer das Feld leert und verlässt, erhält ihn zurück */
  function vorschlag(f,w){if(f.eigen||document.activeElement===f)return;f.value=w==null?"":schoen(w)}
  function zahlenfeld(f,tausender){f.addEventListener("input",function(){f.eigen=true;rechne()});
    f.addEventListener("blur",function(){if(!f.value.trim())f.eigen=false;else if(tausender)f.value=schoen(n(f));rechne()})}
  function feld(box,id,text,wert,komma){var d=el("div"),l=el("label",null,text),f=el("input","field num");f.id=id;l.htmlFor=id;f.type="text";f.autocomplete="off";f.inputMode=komma?"decimal":"numeric";
    if(wert!=null)f.value=wert;d.appendChild(l);d.appendChild(f);box.appendChild(d);zahlenfeld(f,!komma);return f}
  function seite(S,k){var id=function(x){return "w-"+k+"-"+x},l=el("label",null,"Wohnform"),w=el("select","field");l.htmlFor=w.id=id("form");
    [["miete","Miete"],["kauf","Eigentum"]].forEach(function(o){var x=el("option",null,o[1]);x.value=o[0];w.appendChild(x)});
    S.box.appendChild(l);S.box.appendChild(w);S.form=w;
    var zi=el("div"),zl=el("label",null,"Zimmer"),z=el("select","field");zl.htmlFor=z.id=id("zimmer");[1,1.5,2,2.5,3,3.5,4,4.5,5,5.5,6,6.5].forEach(function(i){var o=el("option",null,i===6.5?"6.5 und mehr":String(i));o.value=i;z.appendChild(o)});z.value=4.5;
    zi.appendChild(zl);zi.appendChild(z);S.box.appendChild(zi);S.zimmer=z;S.m2=feld(S.box,id("m2"),"Wohnfläche in m²",100);
    S.mietbox=el("div");S.kaufbox=el("div");S.box.appendChild(S.mietbox);S.box.appendChild(S.kaufbox);
    S.miete=feld(S.mietbox,id("miete"),"Miete pro Monat");S.hinweis=el("p","mute cap");S.mietbox.appendChild(S.hinweis);
    S.preis=feld(S.kaufbox,id("preis"),"Kaufpreis");S.eigen=feld(S.kaufbox,id("eigen"),"Eigenes Geld");S.zins=feld(S.kaufbox,id("zins"),"Hypothekarzins in %","1.5",true);
    S.proM2=el("p","mute cap");S.kaufbox.appendChild(S.proM2);
    S.steuer=feld(S.box,id("steuer"),"Steuern pro Jahr in Franken");S.steuerhinweis=el("p","mute cap");S.box.appendChild(S.steuerhinweis);
    [w,z].forEach(function(x){x.addEventListener("change",rechne)})}
  /* Steuern aus der Tabelle: zwischen den Lohnstufen und nach Kindern anteilig, darüber mit dem höchsten Satz */
  function satz(reihe,lohn){var x=T.lohn,k=x.length-1;if(lohn<=x[0])return reihe[0];if(lohn>=x[k])return reihe[k];var i=1;while(lohn>x[i])i++;return reihe[i-1]+(reihe[i]-reihe[i-1])*(lohn-x[i-1])/(x[i]-x[i-1])}
  function steuern(slug){var t=T&&STEUER[slug],lohn=n($("w-lohn")),art=$("w-stand").value;if(!t||!t.w)return null;
    var s=function(p,l){return l*(satz(t.w[p],l)+satz(T.bund[p],l))/10000},k=Math.min(2,n($("w-kind")));
    return art==="heirat"?s(1,lohn)+(s(2,lohn)-s(1,lohn))*k/2:art==="paar"?2*s(0,lohn/2):s(0,lohn)}
  function hol(slug){if(STEUER[slug])return;STEUER[slug]={};fetch(WURZEL+"steuern/"+slug+".json").then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(d){STEUER[slug]=d;rechne()}).catch(function(){delete STEUER[slug]})}
  function kostenVon(S){var o=D.orte[S.slug],r=D.mieten[o[0]],p=r[Math.min(6,Math.floor(Number(S.zimmer.value)))]||r[0],m2=n(S.m2);hol(S.slug);
    vorschlag(S.miete,Math.round(p*m2/10)*10);var st=steuern(S.slug);vorschlag(S.steuer,st==null?null:Math.round(st/100)*100);
    S.hinweis.textContent=(S.miete.eigen&&m2?"Deine Miete: "+(n(S.miete)/m2).toFixed(1)+" Franken pro m². ":"")+"Durchschnitt Kanton: "+p.toFixed(1)+" Franken pro m²";
    S.steuerhinweis.textContent=S.steuer.eigen&&S.steuer.value?(n(S.steuer)>0&&n(S.steuer)<100?"Hier gehört der Betrag in Franken hin, nicht der Steuerfuss.":"Dein Betrag"+(st==null?"":". Schätzung: "+chf(Math.round(st/100)*100))):
      st==null?"Trag den Betrag aus der Steuerrechnung ein.":"Schätzung aus dem Lohn mit amtlichen Zahlen von 2018"+(STEUER[S.slug].mittel?", Mittel des Kantons":"");
    var kauf=S.form.value==="kauf";S.kaufbox.hidden=!kauf;S.mietbox.hidden=kauf;
    S.proM2.textContent=n(S.preis)&&m2?"Das sind "+chf(n(S.preis)/m2)+" pro m².":"Trag den Preis aus dem Inserat ein.";
    return [kauf?(n(S.preis)?Math.round((Math.max(0,n(S.preis)-n(S.eigen))*n(S.zins)/100+n(S.preis)*.01)/12):null):Math.round(n(S.miete)),
      Math.round(n($("w-erw"))*o[2][2]+n($("w-jung"))*o[2][1]+n($("w-kind"))*o[2][0]),Math.round(kosten(o[1],n($("w-kwh")))/12),S.steuer.value.trim()===""||n(S.steuer)>0&&n(S.steuer)<100?null:Math.round(n(S.steuer)/12)]}
  function rechne(){if(!D)return;A.box.hidden=!A.slug;var b=kostenVon(B),a=A.slug&&kostenVon(A),box=$("w-ergebnis"),t=el("table","kosten"),kopf=t.createTHead().insertRow(),k=t.createTBody(),lohn=n($("w-lohn"))/12;
    /* Eine Zeile zählt nur, wenn sie auf beiden Seiten bekannt ist. Sonst wäre der Vergleich schief */
    var gilt=ZEILEN.map(function(z,i){return b[i]!=null&&(!a||a[i]!=null)}),summe=function(x){return x.reduce(function(s,w,i){return gilt[i]?s+w:s},0)};
    function ohne(){return ZEILEN.filter(function(z,i){return !gilt[i]}).join(" und ")}
    function th(x,s){var c=el("th",null,x);c.scope=s;return c}
    (a?["CHF pro Monat","Heute",G.name,"Unterschied"]:["CHF pro Monat",G.name]).forEach(function(x){kopf.appendChild(th(x,"col"))});
    function zeile(name,x,y,klasse){var r=k.insertRow();if(klasse)r.className=klasse;r.appendChild(th(name,"row"));
      (a?[x,y,x==null||y==null?null:y-x]:[y]).forEach(function(w,i){var c=r.insertCell();c.className="num";c.textContent=w==null?"offen":(Math.round(w)<0?"− ":i===2&&Math.round(w)>0?"+ ":"")+chf(Math.abs(w)).slice(4)})}
    ZEILEN.forEach(function(z,i){zeile(z,a&&a[i],b[i])});
    zeile(gilt.every(Boolean)?"Total":"Total ohne "+ohne(),a&&summe(a),summe(b),"total");
    if(lohn)zeile("Es bleibt vom Bruttolohn",a&&lohn-summe(a),lohn-summe(b));
    box.textContent="";if(a){var d=(summe(b)-summe(a))*12,s=el("p","fazit");
      s.textContent=Math.abs(d)<60?"Beide Orte kosten dich etwa gleich viel"+(gilt.every(Boolean)?".":", "+ohne()+" nicht eingerechnet."):"In "+G.name+" wohnst du pro Jahr rund "+chf(Math.round(Math.abs(d)/100)*100)+(d<0?" günstiger":" teurer")+(gilt.every(Boolean)?".":", "+ohne()+" nicht eingerechnet.");box.appendChild(s)}
    box.appendChild(t)}
  function waehle(){var v=$("w-ort").value,m=$("w-meldung");if(!v.trim()){A.slug=null;m.textContent="Ohne Angabe siehst du nur die Kosten in "+G.name+".";rechne();return}
    lade().then(function(){var h=finde(v);var alt=A.slug;A.slug=h.length===1?h[0][1]:null;if(alt!==A.slug){A.miete.eigen=A.steuer.eigen=false}m.textContent=h.length===1?"Heute: "+h[0][0]:h.length?"Mehrere Treffer: "+h.slice(0,6).map(function(g){return g[0]}).join(", "):"Keine Gemeinde gefunden.";
      if(A.slug)A.box.querySelector("legend").textContent="Heute: "+h[0][0];rechne()})}
  seite(A,"a");seite(B,"b");A.box.hidden=true;vorschlagen($("w-ort"),$("w-liste"));$("w-ort").addEventListener("change",waehle);
  ["erw","jung","kind"].forEach(function(x){$("w-"+x).addEventListener("input",rechne)});["lohn","kwh"].forEach(function(x){zahlenfeld($("w-"+x),true)});$("w-stand").addEventListener("change",rechne);
  fetch(WURZEL+"steuern/bund.json").then(function(r){return r.json()}).then(function(d){T=d;rechne()}).catch(function(){});
  skript("wohnen.js").then(function(){D=window.WOHNEN;rechne()},function(){wohnBereit=false;$("w-meldung").textContent="Die Zahlen konnten nicht geladen werden. Bitte lade die Seite neu."})}

if(!$("gewerk")){route();return}

/* Offerten: 1 Vorhaben, 2 Wunschbetriebe, 3 Anfrage an die Partnerfirma */
var gewerk=$("gewerk"),wahl=[];
function liste(){return G.betriebe[gewerk.value]||[]}
function gewerkText(){return gewerk.options[gewerk.selectedIndex].text}
function wunsch(){return wahl.map(function(i){return liste()[i]}).concat($("eigene").value.split("\n").map(function(z){return {name:z.trim()}}).filter(function(f){return f.name}))}
function schritt(n){
  document.querySelectorAll(".pane").forEach(function(p){p.classList.toggle("on",Number(p.dataset.p)===n)});
  document.querySelectorAll(".steps span").forEach(function(s){s.classList.toggle("on",Number(s.dataset.s)===n)});
  if(n===2)zeigeBetriebe();
  if(n===3){$("fertig").hidden=true;$("sum").textContent="Deine Anfrage: "+gewerkText()+(wunsch().length?". Wunschbetriebe: "+wunsch().map(function(f){return f.name}).join(", "):". Keine Wunschbetriebe gewählt.")}}
function zeigeBetriebe(){var box=$("firms"),l=liste();box.textContent="";$("g2").textContent=gewerkText();
  $("mit").hidden=!l.length;$("ohne").hidden=!!l.length;
  l.forEach(function(f,i){var z=el("label","firm"),c=el("input");c.type="checkbox";c.checked=wahl.indexOf(i)>=0;
    c.addEventListener("change",function(){wahl=c.checked?wahl.concat(i).sort(function(a,b){return a-b}):wahl.filter(function(x){return x!==i})});
    var t=el("span");t.appendChild(el("strong",null,f.name));t.appendChild(el("span","mute",f.adresse||"Adresse nicht erfasst"));
    z.appendChild(c);z.appendChild(t);z.appendChild(el("span","num",f.km.toFixed(1)+" km"));box.appendChild(z)})}
gewerk.addEventListener("change",function(){wahl=[]});
document.querySelectorAll("[data-go]").forEach(function(b){b.addEventListener("click",function(){schritt(Number(b.dataset.go))})});
$("lead").addEventListener("submit",function(e){e.preventDefault();zaehle("offerte/"+gewerk.value+"/"+G.kanton,true);
  var w=function(i){return $(i).value.trim()},betreff="Offertanfrage: "+gewerkText()+" in "+G.name;
  var text="Guten Tag\n\nBitte holen Sie für mich Offerten ein für: "+gewerkText()+"\n"+(w("vorhaben")?"\n"+w("vorhaben")+"\n":"")+
    (wunsch().length?"\nWunschbetriebe:\n"+wunsch().map(function(f){return "- "+f.name+(f.adresse?", "+f.adresse:"")}).join("\n")+"\n":"\nIch habe keine Wunschbetriebe. Bitte schlagen Sie passende Betriebe vor.\n")+
    "\nObjekt: "+w("strasse")+", "+w("ort")+"\nE-Mail: "+w("mail")+(w("tel")?"\nTelefon: "+w("tel"):"")+
    "\n\nMeine Angaben dürfen Sie an die angefragten Betriebe weitergeben.\n\nFreundliche Grüsse\n"+w("vname");
  $("text").textContent=text;$("kopieren").textContent="Text kopieren";
  $("senden").href="mailto:"+G.partner.mail+"?subject="+encodeURIComponent(betreff)+"&body="+encodeURIComponent(text.replace(/\n/g,"\r\n"));
  $("fertig").hidden=false;$("fertig").focus({preventScroll:true});$("fertig").scrollIntoView({block:"start"});location.href=$("senden").href});
$("lead").addEventListener("input",function(){$("fertig").hidden=true});
$("kopieren").addEventListener("click",function(){var b=this;navigator.clipboard.writeText($("text").textContent).then(function(){b.textContent="Kopiert"},function(){$("text").parentNode.open=true;getSelection().selectAllChildren($("text"));b.textContent="Markiert, jetzt kopieren"})});
schritt(1);route();
})();
