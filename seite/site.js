(function(){
"use strict";
function $(i){return document.getElementById(i)}
function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e}
function link(href,txt,cls){var a=el("a",cls,txt);a.href=href;return a}

/* Suche nach Name oder PLZ */
var ALLE=window.GEMEINDEN||[],WURZEL=document.documentElement.dataset.wurzel;
ALLE.forEach(function(g){var o=el("option");o.value=g[0];$("gliste").appendChild(o)});
function finde(v){v=v.trim().toLowerCase();if(!v)return [];
  var h=ALLE.filter(function(g){return g[0].toLowerCase()===v||g[2].indexOf(v)>=0});
  return h.length?h:ALLE.filter(function(g){return g[0].toLowerCase().indexOf(v)===0})}
$("findform").addEventListener("submit",function(e){e.preventDefault();var h=finde($("gsuche").value),m=$("findmsg");
  if(h.length===1){location.href=WURZEL+h[0][1]+"/";return}
  m.textContent=h.length?"Mehrere Treffer: ":"Keine Luzerner Gemeinde mit diesem Namen oder dieser PLZ gefunden.";
  h.forEach(function(g,i){if(i)m.appendChild(document.createTextNode(", "));m.appendChild(link(WURZEL+g[1]+"/",g[0]))});m.hidden=false});

/* Vergangene Anlässe ausblenden */
var jetzt=new Date(),heute=jetzt.getFullYear()+"-"+("0"+(jetzt.getMonth()+1)).slice(-2)+"-"+("0"+jetzt.getDate()).slice(-2);
document.querySelectorAll("[data-datum]").forEach(function(e){if(e.dataset.datum<heute)e.hidden=true});
var an=$("anlaesse");if(an&&!an.querySelector("[data-datum]:not([hidden])"))an.hidden=true;

if(!$("seitendaten"))return;
var G=JSON.parse($("seitendaten").textContent);

/* Reiter */
var TABS=["ueberblick","strom","handwerker","foerdergelder"];
function route(){var h=location.hash.slice(1);if(TABS.indexOf(h)<0)h="ueberblick";
  document.querySelectorAll(".view").forEach(function(v){v.classList.toggle("on",v.dataset.tab===h)});
  document.querySelectorAll("nav.tabs a").forEach(function(a){if(a.getAttribute("href")==="#"+h)a.setAttribute("aria-current","true");else a.removeAttribute("aria-current")})}
addEventListener("hashchange",function(){route();scrollTo(0,0)});route();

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
$("lead").addEventListener("submit",function(e){e.preventDefault();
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
schritt(1);
})();
