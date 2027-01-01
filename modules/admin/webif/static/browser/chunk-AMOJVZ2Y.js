import{a as Fe}from"./chunk-UEQ2W7MP.js";import{d as Ae,e as Re}from"./chunk-BBRJXXPH.js";import{b as Q,e as ue}from"./chunk-WPX5WWQA.js";import{a as Ve}from"./chunk-24I6NVT5.js";import{$a as ke,La as Se,Ma as re,Pa as oe,Ra as ae,Ta as S,Ua as Ne,Va as se,db as Me,j as we,l as Ce,m as Te,n as Be,q as Ee,ta as De}from"./chunk-DZRFJ5D5.js";import{$b as ve,Hb as l,Ib as R,Jb as F,Kb as D,Nb as ne,Ob as G,Pb as H,Pc as Ie,Rb as j,Tc as U,Vb as y,W as z,X,Xb as u,Y as pe,Ya as m,_ as Z,_b as ye,a as J,aa as x,ac as K,ad as v,b as W,bc as q,bd as ie,fb as xe,ga as f,ha as h,ia as T,ja as be,jc as I,kb as P,la as _e,lb as de,mb as O,na as V,ob as te,pb as M,qb as b,ua as ce,wa as k,wc as L,ya as ee,yb as A}from"./chunk-6ZTRSOEU.js";var We=new Set(["int","scene"]),Xe=new Set(["float","num"]);function Qt(i,o,e){if(o)return"select";let n=(i??"").split("(")[0];return n==="bool"?e==="toggle"?"toggle":"select":n==="list"?"list":n==="dict"?"dict":n==="password"?"password":We.has(n)?"number":Xe.has(n)?"decimal":"text"}var Ze=["str","int"];function Yt(i,o){return o&&i!==void 0&&Ze.includes(i)?`hide-${i}`:i}function Jt(i,o){if(o&&o.length>0)return o.map(e=>({label:String(e),value:e}));if((i??"").split("(")[0]==="bool")return[{label:"true",value:!0},{label:"false",value:!1}]}var $=class{constructor(o){this.text=o}},et=["num","int","float"],tt=/token|password|passwd|secret|api_?key/i;function me(i){return(i??"").split("(")[0]}function nt(i){return/^list\((\w+)\)$/.exec(i??"")?.[1]??""}function w(i){return typeof i=="object"&&i!==null}function Le(i){try{let o=JSON.parse(i);return w(o)?o:void 0}catch(o){return}}function it(i,o){let e=i.trim();return et.includes(o)&&e!==""&&!isNaN(Number(e))?Number(e):o==="bool"&&["true","false"].includes(e.toLowerCase())?e.toLowerCase()==="true":i}function le(i){return Array.isArray(i)?`[${i.map(le).join(", ")}]`:w(i)?`{${Object.entries(i).map(([e,n])=>`${JSON.stringify(e)}: ${le(n)}`).join(", ")}}`:JSON.stringify(i)??"null"}function rt(i,o){return w(i)&&w(o)?JSON.stringify(i)===JSON.stringify(o):Object.is(i??null,o??null)}function fe(i){return w(i)&&Object.entries(i).some(([o,e])=>!Array.isArray(i)&&tt.test(o)||fe(e))}function Ue(i,o){if(i==null)return"";if(i instanceof $)return i.text;if(!w(i))return String(i);if(!Array.isArray(i))return JSON.stringify(i,null,2);if(i.length===0)return me(o)==="list"?"":"[]";if(me(o)==="list"&&!i.some(w)){let e=i.join(" | ");if(rt(he(e,o),i))return e}return i.some(w)?`[
${i.map(le).join(`,
`)}
]`:le(i)}function he(i,o,e=!1){let n=me(o),t=i.trim();if(n!=="list"&&n!=="dict")return e&&t!==""?Le(t)??new $(i):i;if(t==="")return null;if(n==="list"&&!/^[[{]/.test(t))return t.split(/[|\n]/).map(s=>s.trim()).filter(s=>s!=="").map(s=>it(s,nt(o)));let r=Le(t);return r&&Array.isArray(r)===(n==="list")?r:new $(i)}function ot(i,o){let e=[],n=i.value;if(n instanceof $)return[{code:"invalid_structure"}];if(w(n)){let t=Array.isArray(n)&&n.length===0;return i.mandatory&&t?[{code:"mandatory_value"}]:[]}if(n!==null&&n!==""){let t=String(i.type).toLowerCase(),r=n;t==="knx_ga"&&!o.isKnxGroupaddress(r)&&e.push({code:"invalid_knx_address",value:r}),t==="mac"&&!o.isMac(r)&&e.push({code:"invalid_mac_address",value:r}),t==="ipv4"&&!o.isIpv4(r)&&e.push({code:"invalid_ip_address",value:r,version:"v4"}),t==="ipv6"&&!o.isIpv6(r)&&e.push({code:"invalid_ip_address",value:r,version:"v6"}),t==="ip"&&!o.isIpv4(r)&&!o.isIpv6(r)&&!o.isHostname(r)&&e.push({code:"invalid_hostname",value:r})}return n!==null&&n<i.valid_min&&e.push({code:"below_min",value:n,min:i.valid_min}),n!==null&&n>i.valid_max&&e.push({code:"above_max",value:n,max:i.valid_max}),(n==null||n==="")&&i.mandatory&&e.push({code:"mandatory_value"}),e}function en(i,o){switch(i.code){case"invalid_knx_address":return`'${i.value}' ${o("PLUGIN.INVALID_KNX_ADDRESS")}`;case"invalid_mac_address":return`'${i.value}' ${o("PLUGIN.INVALID_MAC_ADDRESS")}`;case"invalid_ip_address":return`'${i.value}' ${o("PLUGIN.INVALID_IP_ADDRESS")} (${i.version})`;case"invalid_hostname":return`'${i.value}' ${o("PLUGIN.INVALID_HOSTNAME")}`;case"below_min":return`${o("PLUGIN.DEFINED_MIN")} '${i.min}', ${o("PLUGIN.ACTUAL_VALUE")} '${i.value}'`;case"above_max":return`${o("PLUGIN.DEFINED_MAX")} '${i.max}', ${o("PLUGIN.ACTUAL_VALUE")} '${i.value}'`;case"mandatory_value":return o("PLUGIN.MANDATORY_VALUE");case"invalid_structure":return o("PLUGIN.INVALID_STRUCTURE")}}function tn(i,o,e){for(let n of i){let t=n.key.trim();if(t==="")continue;let r=ot(W(J({},o(t)),{value:n.value}),e);if(r.length>0)return{key:t,error:r[r.length-1]}}return null}var at=["data-p-icon","angle-down"],$e=(()=>{class i extends se{static \u0275fac=(()=>{let e;return function(t){return(e||(e=k(i)))(t||i)}})();static \u0275cmp=P({type:i,selectors:[["","data-p-icon","angle-down"]],features:[M],attrs:at,decls:1,vars:0,consts:[["d","M3.58659 4.5007C3.68513 4.50023 3.78277 4.51945 3.87379 4.55723C3.9648 4.59501 4.04735 4.65058 4.11659 4.7207L7.11659 7.7207L10.1166 4.7207C10.2619 4.65055 10.4259 4.62911 10.5843 4.65956C10.7427 4.69002 10.8871 4.77074 10.996 4.88976C11.1049 5.00877 11.1726 5.15973 11.1889 5.32022C11.2052 5.48072 11.1693 5.6422 11.0866 5.7807L7.58659 9.2807C7.44597 9.42115 7.25534 9.50004 7.05659 9.50004C6.85784 9.50004 6.66722 9.42115 6.52659 9.2807L3.02659 5.7807C2.88614 5.64007 2.80725 5.44945 2.80725 5.2507C2.80725 5.05195 2.88614 4.86132 3.02659 4.7207C3.09932 4.64685 3.18675 4.58911 3.28322 4.55121C3.37969 4.51331 3.48305 4.4961 3.58659 4.5007Z","fill","currentColor"]],template:function(n,t){n&1&&(T(),ne(0,"path",0))},encapsulation:2})}return i})();var st=["data-p-icon","angle-up"],ze=(()=>{class i extends se{static \u0275fac=(()=>{let e;return function(t){return(e||(e=k(i)))(t||i)}})();static \u0275cmp=P({type:i,selectors:[["","data-p-icon","angle-up"]],features:[M],attrs:st,decls:1,vars:0,consts:[["d","M10.4134 9.49931C10.3148 9.49977 10.2172 9.48055 10.1262 9.44278C10.0352 9.405 9.95263 9.34942 9.88338 9.27931L6.88338 6.27931L3.88338 9.27931C3.73811 9.34946 3.57409 9.3709 3.41567 9.34044C3.25724 9.30999 3.11286 9.22926 3.00395 9.11025C2.89504 8.99124 2.82741 8.84028 2.8111 8.67978C2.79478 8.51928 2.83065 8.35781 2.91338 8.21931L6.41338 4.71931C6.55401 4.57886 6.74463 4.49997 6.94338 4.49997C7.14213 4.49997 7.33276 4.57886 7.47338 4.71931L10.9734 8.21931C11.1138 8.35994 11.1927 8.55056 11.1927 8.74931C11.1927 8.94806 11.1138 9.13868 10.9734 9.27931C10.9007 9.35315 10.8132 9.41089 10.7168 9.44879C10.6203 9.48669 10.5169 9.5039 10.4134 9.49931Z","fill","currentColor"]],template:function(n,t){n&1&&(T(),ne(0,"path",0))},encapsulation:2})}return i})();var Pe=`
    .p-inputnumber {
        display: inline-flex;
        position: relative;
    }

    .p-inputnumber-button {
        display: flex;
        align-items: center;
        justify-content: center;
        flex: 0 0 auto;
        cursor: pointer;
        background: dt('inputnumber.button.background');
        color: dt('inputnumber.button.color');
        width: dt('inputnumber.button.width');
        transition:
            background dt('inputnumber.transition.duration'),
            color dt('inputnumber.transition.duration'),
            border-color dt('inputnumber.transition.duration'),
            outline-color dt('inputnumber.transition.duration');
    }

    .p-inputnumber-button:disabled {
        cursor: auto;
    }

    .p-inputnumber-button:not(:disabled):hover {
        background: dt('inputnumber.button.hover.background');
        color: dt('inputnumber.button.hover.color');
    }

    .p-inputnumber-button:not(:disabled):active {
        background: dt('inputnumber.button.active.background');
        color: dt('inputnumber.button.active.color');
    }

    .p-inputnumber-stacked .p-inputnumber-button {
        position: relative;
        flex: 1 1 auto;
        border: 0 none;
    }

    .p-inputnumber-stacked .p-inputnumber-button-group {
        display: flex;
        flex-direction: column;
        position: absolute;
        inset-block-start: 1px;
        inset-inline-end: 1px;
        height: calc(100% - 2px);
        z-index: 1;
    }

    .p-inputnumber-stacked .p-inputnumber-increment-button {
        padding: 0;
        border-start-end-radius: calc(dt('inputnumber.button.border.radius') - 1px);
    }

    .p-inputnumber-stacked .p-inputnumber-decrement-button {
        padding: 0;
        border-end-end-radius: calc(dt('inputnumber.button.border.radius') - 1px);
    }

    .p-inputnumber-stacked .p-inputnumber-input {
        padding-inline-end: calc(dt('inputnumber.button.width') + dt('form.field.padding.x'));
    }

    .p-inputnumber-horizontal .p-inputnumber-button {
        border: 1px solid dt('inputnumber.button.border.color');
    }

    .p-inputnumber-horizontal .p-inputnumber-button:hover {
        border-color: dt('inputnumber.button.hover.border.color');
    }

    .p-inputnumber-horizontal .p-inputnumber-button:active {
        border-color: dt('inputnumber.button.active.border.color');
    }

    .p-inputnumber-horizontal .p-inputnumber-increment-button {
        order: 3;
        border-start-end-radius: dt('inputnumber.button.border.radius');
        border-end-end-radius: dt('inputnumber.button.border.radius');
        border-inline-start: 0 none;
    }

    .p-inputnumber-horizontal .p-inputnumber-input {
        order: 2;
        border-radius: 0;
    }

    .p-inputnumber-horizontal .p-inputnumber-decrement-button {
        order: 1;
        border-start-start-radius: dt('inputnumber.button.border.radius');
        border-end-start-radius: dt('inputnumber.button.border.radius');
        border-inline-end: 0 none;
    }

    .p-floatlabel:has(.p-inputnumber-horizontal) label {
        margin-inline-start: dt('inputnumber.button.width');
    }

    .p-inputnumber-vertical {
        flex-direction: column;
    }

    .p-inputnumber-vertical .p-inputnumber-button {
        border: 1px solid dt('inputnumber.button.border.color');
        padding: dt('inputnumber.button.vertical.padding');
    }

    .p-inputnumber-vertical .p-inputnumber-button:hover {
        border-color: dt('inputnumber.button.hover.border.color');
    }

    .p-inputnumber-vertical .p-inputnumber-button:active {
        border-color: dt('inputnumber.button.active.border.color');
    }

    .p-inputnumber-vertical .p-inputnumber-increment-button {
        order: 1;
        border-start-start-radius: dt('inputnumber.button.border.radius');
        border-start-end-radius: dt('inputnumber.button.border.radius');
        width: 100%;
        border-block-end: 0 none;
    }

    .p-inputnumber-vertical .p-inputnumber-input {
        order: 2;
        border-radius: 0;
        text-align: center;
    }

    .p-inputnumber-vertical .p-inputnumber-decrement-button {
        order: 3;
        border-end-start-radius: dt('inputnumber.button.border.radius');
        border-end-end-radius: dt('inputnumber.button.border.radius');
        width: 100%;
        border-block-start: 0 none;
    }

    .p-inputnumber-input {
        flex: 1 1 auto;
    }

    .p-inputnumber-fluid {
        width: 100%;
    }

    .p-inputnumber-fluid .p-inputnumber-input {
        width: 1%;
    }

    .p-inputnumber-fluid.p-inputnumber-vertical .p-inputnumber-input {
        width: 100%;
    }

    .p-inputnumber:has(.p-inputtext-sm) .p-inputnumber-button .p-icon {
        font-size: dt('form.field.sm.font.size');
        width: dt('form.field.sm.font.size');
        height: dt('form.field.sm.font.size');
    }

    .p-inputnumber:has(.p-inputtext-lg) .p-inputnumber-button .p-icon {
        font-size: dt('form.field.lg.font.size');
        width: dt('form.field.lg.font.size');
        height: dt('form.field.lg.font.size');
    }

    .p-inputnumber-clear-icon {
        position: absolute;
        top: 50%;
        margin-top: -0.5rem;
        cursor: pointer;
        inset-inline-end: dt('form.field.padding.x');
        color: dt('form.field.icon.color');
    }

    .p-inputnumber:has(.p-inputnumber-clear-icon) .p-inputnumber-input {
        padding-inline-end: calc((dt('form.field.padding.x') * 2) + dt('icon.size'));
    }

    .p-inputnumber-stacked .p-inputnumber-clear-icon {
        inset-inline-end: calc(dt('inputnumber.button.width') + dt('form.field.padding.x'));
    }

    .p-inputnumber-stacked:has(.p-inputnumber-clear-icon) .p-inputnumber-input {
        padding-inline-end: calc(dt('inputnumber.button.width') + (dt('form.field.padding.x') * 2) + dt('icon.size'));
    }

    .p-inputnumber-horizontal .p-inputnumber-clear-icon {
        inset-inline-end: calc(dt('inputnumber.button.width') + dt('form.field.padding.x'));
    }
`;var lt=["clearicon"],pt=["incrementbuttonicon"],ct=["decrementbuttonicon"],dt=["input"];function mt(i,o){if(i&1){let e=j();T(),R(0,"svg",7),y("click",function(){f(e);let t=u(2);return h(t.clear())}),F()}if(i&2){let e=u(2);I(e.cx("clearIcon")),l("pBind",e.ptm("clearIcon"))}}function ft(i,o){}function ht(i,o){i&1&&b(0,ft,0,0,"ng-template")}function gt(i,o){if(i&1){let e=j();R(0,"span",8),y("click",function(){f(e);let t=u(2);return h(t.clear())}),b(1,ht,1,0,null,9),F()}if(i&2){let e=u(2);I(e.cx("clearIcon")),l("pBind",e.ptm("clearIcon")),m(),l("ngTemplateOutlet",e.clearIconTemplate||e._clearIconTemplate)}}function bt(i,o){if(i&1&&(G(0),b(1,mt,1,3,"svg",5)(2,gt,2,4,"span",6),H()),i&2){let e=u();m(),l("ngIf",!e.clearIconTemplate&&!e._clearIconTemplate),m(),l("ngIf",e.clearIconTemplate||e._clearIconTemplate)}}function _t(i,o){if(i&1&&D(0,"span",13),i&2){let e=u(2);l("pBind",e.ptm("incrementButtonIcon"))("ngClass",e.incrementButtonIcon)}}function xt(i,o){if(i&1&&(T(),D(0,"svg",15)),i&2){let e=u(3);l("pBind",e.ptm("incrementButtonIcon"))}}function yt(i,o){}function vt(i,o){i&1&&b(0,yt,0,0,"ng-template")}function It(i,o){if(i&1&&(G(0),b(1,xt,1,1,"svg",14)(2,vt,1,0,null,9),H()),i&2){let e=u(2);m(),l("ngIf",!e.incrementButtonIconTemplate&&!e._incrementButtonIconTemplate),m(),l("ngTemplateOutlet",e.incrementButtonIconTemplate||e._incrementButtonIconTemplate)}}function wt(i,o){if(i&1&&D(0,"span",13),i&2){let e=u(2);l("pBind",e.ptm("decrementButtonIcon"))("ngClass",e.decrementButtonIcon)}}function Ct(i,o){if(i&1&&(T(),D(0,"svg",17)),i&2){let e=u(3);l("pBind",e.ptm("decrementButtonIcon"))}}function Tt(i,o){}function Bt(i,o){i&1&&b(0,Tt,0,0,"ng-template")}function Et(i,o){if(i&1&&(G(0),b(1,Ct,1,1,"svg",16)(2,Bt,1,0,null,9),H()),i&2){let e=u(2);m(),l("ngIf",!e.decrementButtonIconTemplate&&!e._decrementButtonIconTemplate),m(),l("ngTemplateOutlet",e.decrementButtonIconTemplate||e._decrementButtonIconTemplate)}}function Dt(i,o){if(i&1){let e=j();R(0,"span",10)(1,"button",11),y("mousedown",function(t){f(e);let r=u();return h(r.onUpButtonMouseDown(t))})("mouseup",function(){f(e);let t=u();return h(t.onUpButtonMouseUp())})("mouseleave",function(){f(e);let t=u();return h(t.onUpButtonMouseLeave())})("keydown",function(t){f(e);let r=u();return h(r.onUpButtonKeyDown(t))})("keyup",function(){f(e);let t=u();return h(t.onUpButtonKeyUp())}),b(2,_t,1,2,"span",12)(3,It,3,2,"ng-container",2),F(),R(4,"button",11),y("mousedown",function(t){f(e);let r=u();return h(r.onDownButtonMouseDown(t))})("mouseup",function(){f(e);let t=u();return h(t.onDownButtonMouseUp())})("mouseleave",function(){f(e);let t=u();return h(t.onDownButtonMouseLeave())})("keydown",function(t){f(e);let r=u();return h(r.onDownButtonKeyDown(t))})("keyup",function(){f(e);let t=u();return h(t.onDownButtonKeyUp())}),b(5,wt,1,2,"span",12)(6,Et,3,2,"ng-container",2),F()()}if(i&2){let e=u();I(e.cx("buttonGroup")),l("pBind",e.ptm("buttonGroup")),A("data-p",e.dataP),m(),I(e.cn(e.cx("incrementButton"),e.incrementButtonClass)),l("pBind",e.ptm("incrementButton")),A("disabled",e.$disabled()?"":void 0)("aria-hidden",!0)("data-p",e.dataP),m(),l("ngIf",e.incrementButtonIcon),m(),l("ngIf",!e.incrementButtonIcon),m(),I(e.cn(e.cx("decrementButton"),e.decrementButtonClass)),l("pBind",e.ptm("decrementButton")),A("disabled",e.$disabled()?"":void 0)("aria-hidden",!0)("data-p",e.dataP),m(),l("ngIf",e.decrementButtonIcon),m(),l("ngIf",!e.decrementButtonIcon)}}function St(i,o){if(i&1&&D(0,"span",13),i&2){let e=u(2);l("pBind",e.ptm("incrementButtonIcon"))("ngClass",e.incrementButtonIcon)}}function Nt(i,o){if(i&1&&(T(),D(0,"svg",15)),i&2){let e=u(3);l("pBind",e.ptm("incrementButtonIcon"))}}function Vt(i,o){}function kt(i,o){i&1&&b(0,Vt,0,0,"ng-template")}function Mt(i,o){if(i&1&&(G(0),b(1,Nt,1,1,"svg",14)(2,kt,1,0,null,9),H()),i&2){let e=u(2);m(),l("ngIf",!e.incrementButtonIconTemplate&&!e._incrementButtonIconTemplate),m(),l("ngTemplateOutlet",e.incrementButtonIconTemplate||e._incrementButtonIconTemplate)}}function At(i,o){if(i&1){let e=j();R(0,"button",11),y("mousedown",function(t){f(e);let r=u();return h(r.onUpButtonMouseDown(t))})("mouseup",function(){f(e);let t=u();return h(t.onUpButtonMouseUp())})("mouseleave",function(){f(e);let t=u();return h(t.onUpButtonMouseLeave())})("keydown",function(t){f(e);let r=u();return h(r.onUpButtonKeyDown(t))})("keyup",function(){f(e);let t=u();return h(t.onUpButtonKeyUp())}),b(1,St,1,2,"span",12)(2,Mt,3,2,"ng-container",2),F()}if(i&2){let e=u();I(e.cn(e.cx("incrementButton"),e.incrementButtonClass)),l("pBind",e.ptm("incrementButton")),A("disabled",e.$disabled()?"":void 0)("aria-hidden",!0)("data-p",e.dataP),m(),l("ngIf",e.incrementButtonIcon),m(),l("ngIf",!e.incrementButtonIcon)}}function Rt(i,o){if(i&1&&D(0,"span",13),i&2){let e=u(2);l("pBind",e.ptm("decrementButtonIcon"))("ngClass",e.decrementButtonIcon)}}function Ft(i,o){if(i&1&&(T(),D(0,"svg",17)),i&2){let e=u(3);l("pBind",e.ptm("decrementButtonIcon"))}}function Lt(i,o){}function Ut(i,o){i&1&&b(0,Lt,0,0,"ng-template")}function $t(i,o){if(i&1&&(G(0),b(1,Ft,1,1,"svg",16)(2,Ut,1,0,null,9),H()),i&2){let e=u(2);m(),l("ngIf",!e.decrementButtonIconTemplate&&!e._decrementButtonIconTemplate),m(),l("ngTemplateOutlet",e.decrementButtonIconTemplate||e._decrementButtonIconTemplate)}}function zt(i,o){if(i&1){let e=j();R(0,"button",11),y("mousedown",function(t){f(e);let r=u();return h(r.onDownButtonMouseDown(t))})("mouseup",function(){f(e);let t=u();return h(t.onDownButtonMouseUp())})("mouseleave",function(){f(e);let t=u();return h(t.onDownButtonMouseLeave())})("keydown",function(t){f(e);let r=u();return h(r.onDownButtonKeyDown(t))})("keyup",function(){f(e);let t=u();return h(t.onDownButtonKeyUp())}),b(1,Rt,1,2,"span",12)(2,$t,3,2,"ng-container",2),F()}if(i&2){let e=u();I(e.cn(e.cx("decrementButton"),e.decrementButtonClass)),l("pBind",e.ptm("decrementButton")),A("disabled",e.$disabled()?"":void 0)("aria-hidden",!0)("data-p",e.dataP),m(),l("ngIf",e.decrementButtonIcon),m(),l("ngIf",!e.decrementButtonIcon)}}var Pt=`
    ${Pe}

    /* For PrimeNG */
    p-inputNumber.ng-invalid.ng-dirty > .p-inputtext,
    p-input-number.ng-invalid.ng-dirty > .p-inputtext,
    p-inputnumber.ng-invalid.ng-dirty > .p-inputtext {
        border-color: dt('inputtext.invalid.border.color');
    }

    p-inputNumber.ng-invalid.ng-dirty > .p-inputtext:enabled:focus,
    p-input-number.ng-invalid.ng-dirty > .p-inputtext:enabled:focus,
    p-inputnumber.ng-invalid.ng-dirty > .p-inputtext:enabled:focus {
        border-color: dt('inputtext.focus.border.color');
    }

    p-inputNumber.ng-invalid.ng-dirty > .p-inputtext::placeholder,
    p-input-number.ng-invalid.ng-dirty > .p-inputtext::placeholder,
    p-inputnumber.ng-invalid.ng-dirty > .p-inputtext::placeholder {
        color: dt('inputtext.invalid.placeholder.color');
    }
`,Ot={root:({instance:i})=>["p-inputnumber p-component p-inputwrapper",{"p-inputwrapper-filled":i.$filled()||i.allowEmpty===!1,"p-inputwrapper-focus":i.focused,"p-inputnumber-stacked":i.showButtons&&i.buttonLayout==="stacked","p-inputnumber-horizontal":i.showButtons&&i.buttonLayout==="horizontal","p-inputnumber-vertical":i.showButtons&&i.buttonLayout==="vertical","p-inputnumber-fluid":i.hasFluid,"p-invalid":i.invalid()}],pcInputText:"p-inputnumber-input",buttonGroup:"p-inputnumber-button-group",incrementButton:({instance:i})=>["p-inputnumber-button p-inputnumber-increment-button",{"p-disabled":i.showButtons&&i.max()!=null&&i.maxlength()}],decrementButton:({instance:i})=>["p-inputnumber-button p-inputnumber-decrement-button",{"p-disabled":i.showButtons&&i.min()!=null&&i.minlength()}],clearIcon:"p-inputnumber-clear-icon"},Oe=(()=>{class i extends oe{name="inputnumber";style=Pt;classes=Ot;static \u0275fac=(()=>{let e;return function(t){return(e||(e=k(i)))(t||i)}})();static \u0275prov=X({token:i,factory:i.\u0275fac})}return i})();var Ge=new Z("INPUTNUMBER_INSTANCE"),Gt={provide:Q,useExisting:z(()=>He),multi:!0},He=(()=>{class i extends Fe{injector;componentName="InputNumber";$pcInputNumber=x(Ge,{optional:!0,skipSelf:!0})??void 0;_componentStyle=x(Oe);bindDirectiveInstance=x(S,{self:!0});onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptms(["host","root"]))}showButtons=!1;format=!0;buttonLayout="stacked";inputId;styleClass;placeholder;tabindex;title;ariaLabelledBy;ariaDescribedBy;ariaLabel;ariaRequired;autocomplete;incrementButtonClass;decrementButtonClass;incrementButtonIcon;decrementButtonIcon;readonly;allowEmpty=!0;locale;localeMatcher;mode="decimal";currency;currencyDisplay;useGrouping=!0;minFractionDigits;maxFractionDigits;prefix;suffix;inputStyle;inputStyleClass;showClear=!1;autofocus;onInput=new V;onFocus=new V;onBlur=new V;onKeyDown=new V;onClear=new V;clearIconTemplate;incrementButtonIconTemplate;decrementButtonIconTemplate;templates;input;_clearIconTemplate;_incrementButtonIconTemplate;_decrementButtonIconTemplate;value;focused;initialized;groupChar="";prefixChar="";suffixChar="";isSpecialChar;timer;lastValue;_numeral;numberFormat;_decimal;_decimalChar="";_group;_minusSign;_currency;_prefix;_suffix;_index;ngControl=null;constructor(e){super(),this.injector=e}onChanges(e){["locale","localeMatcher","mode","currency","currencyDisplay","useGrouping","minFractionDigits","maxFractionDigits","prefix","suffix"].some(t=>!!e[t])&&this.updateConstructParser()}onInit(){this.ngControl=this.injector.get(ue,null,{optional:!0}),this.constructParser(),this.initialized=!0}onAfterContentInit(){this.templates.forEach(e=>{switch(e.getType()){case"clearicon":this._clearIconTemplate=e.template;break;case"incrementbuttonicon":this._incrementButtonIconTemplate=e.template;break;case"decrementbuttonicon":this._decrementButtonIconTemplate=e.template;break}})}getOptions(){let e=(a,s,p)=>{if(!(a==null||isNaN(a)||!isFinite(a)))return Math.max(s,Math.min(p,Math.floor(a)))},n=e(this.minFractionDigits,0,20),t=e(this.maxFractionDigits,0,100),r=n!=null&&t!=null&&n>t?t:n;return{localeMatcher:this.localeMatcher,style:this.mode,currency:this.currency,currencyDisplay:this.currencyDisplay,useGrouping:this.useGrouping,minimumFractionDigits:r,maximumFractionDigits:t}}constructParser(){let e=this.getOptions(),n=Object.fromEntries(Object.entries(e).filter(([a,s])=>s!==void 0));this.numberFormat=new Intl.NumberFormat(this.locale,n);let t=[...new Intl.NumberFormat(this.locale,{useGrouping:!1}).format(9876543210)].reverse(),r=new Map(t.map((a,s)=>[a,s]));this._numeral=new RegExp(`[${t.join("")}]`,"g"),this._group=this.getGroupingExpression(),this._minusSign=this.getMinusSignExpression(),this._currency=this.getCurrencyExpression(),this._decimal=this.getDecimalExpression(),this._decimalChar=this.getDecimalChar(),this._suffix=this.getSuffixExpression(),this._prefix=this.getPrefixExpression(),this._index=a=>r.get(a)}updateConstructParser(){this.initialized&&this.constructParser()}escapeRegExp(e){return e.replace(/[-[\]{}()*+?.,\\^$|#\s]/g,"\\$&")}getDecimalExpression(){let e=this.getDecimalChar();return new RegExp(`[${e}]`,"g")}getDecimalChar(){return new Intl.NumberFormat(this.locale,W(J({},this.getOptions()),{useGrouping:!1})).format(1.1).replace(this._currency,"").trim().replace(this._numeral,"")}getGroupingExpression(){let e=new Intl.NumberFormat(this.locale,{useGrouping:!0});return this.groupChar=e.format(1e6).trim().replace(this._numeral,"").charAt(0),new RegExp(`[${this.groupChar}]`,"g")}getMinusSignExpression(){let e=new Intl.NumberFormat(this.locale,{useGrouping:!1});return new RegExp(`[${e.format(-1).trim().replace(this._numeral,"")}]`,"g")}getCurrencyExpression(){if(this.currency){let e=new Intl.NumberFormat(this.locale,{style:"currency",currency:this.currency,currencyDisplay:this.currencyDisplay,minimumFractionDigits:0,maximumFractionDigits:0});return new RegExp(`[${e.format(1).replace(/\s/g,"").replace(this._numeral,"").replace(this._group,"")}]`,"g")}return new RegExp("[]","g")}getPrefixExpression(){if(this.prefix)this.prefixChar=this.prefix;else{let e=new Intl.NumberFormat(this.locale,{style:this.mode,currency:this.currency,currencyDisplay:this.currencyDisplay});this.prefixChar=e.format(1).split("1")[0]}return new RegExp(`${this.escapeRegExp(this.prefixChar||"")}`,"g")}getSuffixExpression(){if(this.suffix)this.suffixChar=this.suffix;else{let e=new Intl.NumberFormat(this.locale,{style:this.mode,currency:this.currency,currencyDisplay:this.currencyDisplay,minimumFractionDigits:0,maximumFractionDigits:0});this.suffixChar=e.format(1).split("1")[1]}return new RegExp(`${this.escapeRegExp(this.suffixChar||"")}`,"g")}formatValue(e){if(e!=null){if(e==="-")return e;if(this.format){let t=new Intl.NumberFormat(this.locale,this.getOptions()).format(e);return this.prefix&&e!=this.prefix&&(t=this.prefix+t),this.suffix&&e!=this.suffix&&(t=t+this.suffix),t}return e.toString()}return""}parseValue(e){let n=this._suffix?new RegExp(this._suffix,""):/(?:)/,t=this._prefix?new RegExp(this._prefix,""):/(?:)/,r=this._currency?new RegExp(this._currency,""):/(?:)/,a=e.replace(n,"").replace(t,"").trim().replace(/\s/g,"").replace(r,"").replace(this._group,"").replace(this._minusSign,"-").replace(this._decimal,".").replace(this._numeral,this._index);if(a){if(a==="-")return a;let s=+a;return isNaN(s)?null:s}return null}repeat(e,n,t){if(this.readonly)return;let r=n||500;this.clearTimer(),this.timer=setTimeout(()=>{this.repeat(e,40,t)},r),this.spin(e,t)}spin(e,n){let t=(this.step()??1)*n,r=this.parseValue(this.input?.nativeElement.value)||0,a=this.validateValue(r+t),s=this.maxlength();s&&s<this.formatValue(a).length||(this.updateInput(a,null,"spin",null),this.updateModel(e,a),this.handleOnInput(e,r,a))}clear(){this.value=null,this.onModelChange(this.value),this.onClear.emit()}onUpButtonMouseDown(e){if(e.button===2){this.clearTimer();return}this.$disabled()||(this.input?.nativeElement.focus(),this.repeat(e,null,1),e.preventDefault())}onUpButtonMouseUp(){this.$disabled()||this.clearTimer()}onUpButtonMouseLeave(){this.$disabled()||this.clearTimer()}onUpButtonKeyDown(e){(e.keyCode===32||e.keyCode===13)&&this.repeat(e,null,1)}onUpButtonKeyUp(){this.$disabled()||this.clearTimer()}onDownButtonMouseDown(e){if(e.button===2){this.clearTimer();return}this.$disabled()||(this.input?.nativeElement.focus(),this.repeat(e,null,-1),e.preventDefault())}onDownButtonMouseUp(){this.$disabled()||this.clearTimer()}onDownButtonMouseLeave(){this.$disabled()||this.clearTimer()}onDownButtonKeyUp(){this.$disabled()||this.clearTimer()}onDownButtonKeyDown(e){(e.keyCode===32||e.keyCode===13)&&this.repeat(e,null,-1)}onUserInput(e){this.readonly||(this.isSpecialChar&&(e.target.value=this.lastValue),this.isSpecialChar=!1)}onInputKeyDown(e){if(this.readonly)return;if(this.lastValue=e.target.value,e.shiftKey||e.altKey){this.isSpecialChar=!0;return}let n=e.target.selectionStart,t=e.target.selectionEnd,r=e.target.value,a=null;switch(e.altKey&&e.preventDefault(),e.key){case"ArrowUp":this.spin(e,1),e.preventDefault();break;case"ArrowDown":this.spin(e,-1),e.preventDefault();break;case"ArrowLeft":for(let s=n;s<=r.length;s++){let p=s===0?0:s-1;if(this.isNumeralChar(r.charAt(p))){this.input.nativeElement.setSelectionRange(s,s);break}}break;case"ArrowRight":for(let s=t;s>=0;s--)if(this.isNumeralChar(r.charAt(s))){this.input.nativeElement.setSelectionRange(s,s);break}break;case"Tab":case"Enter":a=this.validateValue(this.parseValue(this.input.nativeElement.value)),this.input.nativeElement.value=this.formatValue(a),this.input.nativeElement.setAttribute("aria-valuenow",a),this.updateModel(e,a);break;case"Backspace":{if(e.preventDefault(),n===t){if(n==1&&this.prefix||n==r.length&&this.suffix)break;let s=r.charAt(n-1),{decimalCharIndex:p,decimalCharIndexWithoutPrefix:d}=this.getDecimalCharIndexes(r);if(this.isNumeralChar(s)){let c=this.getDecimalLength(r);if(this._group.test(s))this._group.lastIndex=0,a=r.slice(0,n-2)+r.slice(n-1);else if(this._decimal.test(s))this._decimal.lastIndex=0,c?this.input?.nativeElement.setSelectionRange(n-1,n-1):a=r.slice(0,n-1)+r.slice(n);else if(p>0&&n>p){let _=this.isDecimalMode()&&(this.minFractionDigits||0)<c?"":"0";a=r.slice(0,n-1)+_+r.slice(n)}else d===1?(a=r.slice(0,n-1)+"0"+r.slice(n),a=this.parseValue(a)>0?a:""):a=r.slice(0,n-1)+r.slice(n)}else this.mode==="currency"&&this._currency&&s.search(this._currency)!=-1&&(a=r.slice(1));this.updateValue(e,a,null,"delete-single")}else a=this.deleteRange(r,n,t),this.updateValue(e,a,null,"delete-range");break}case"Delete":if(e.preventDefault(),n===t){if(n==0&&this.prefix||n==r.length-1&&this.suffix)break;let s=r.charAt(n),{decimalCharIndex:p,decimalCharIndexWithoutPrefix:d}=this.getDecimalCharIndexes(r);if(this.isNumeralChar(s)){let c=this.getDecimalLength(r);if(this._group.test(s))this._group.lastIndex=0,a=r.slice(0,n)+r.slice(n+2);else if(this._decimal.test(s))this._decimal.lastIndex=0,c?this.input?.nativeElement.setSelectionRange(n+1,n+1):a=r.slice(0,n)+r.slice(n+1);else if(p>0&&n>p){let _=this.isDecimalMode()&&(this.minFractionDigits||0)<c?"":"0";a=r.slice(0,n)+_+r.slice(n+1)}else d===1?(a=r.slice(0,n)+"0"+r.slice(n+1),a=this.parseValue(a)>0?a:""):a=r.slice(0,n)+r.slice(n+1)}this.updateValue(e,a,null,"delete-back-single")}else a=this.deleteRange(r,n,t),this.updateValue(e,a,null,"delete-range");break;case"Home":this.min()&&(this.updateModel(e,this.min()),e.preventDefault());break;case"End":this.max()&&(this.updateModel(e,this.max()),e.preventDefault());break;default:break}this.onKeyDown.emit(e)}onInputKeyPress(e){if(this.readonly)return;let n=e.which||e.keyCode,t=String.fromCharCode(n),r=this.isDecimalSign(t),a=this.isMinusSign(t);n!=13&&e.preventDefault(),!r&&e.code==="NumpadDecimal"&&(r=!0,t=this._decimalChar,n=t.charCodeAt(0));let{value:s,selectionStart:p,selectionEnd:d}=this.input.nativeElement,c=this.parseValue(s+t),_=c!=null?c.toString():"",N=s.substring(p,d),g=this.parseValue(N),B=g!=null?g.toString():"";if(p!==d&&B.length>0){this.insert(e,t,{isDecimalSign:r,isMinusSign:a});return}let C=this.maxlength();C&&_.length>C||(48<=n&&n<=57||a||r)&&this.insert(e,t,{isDecimalSign:r,isMinusSign:a})}onPaste(e){if(!this.$disabled()&&!this.readonly){e.preventDefault();let n=(e.clipboardData||this.document.defaultView.clipboardData).getData("Text");if(this.inputId==="integeronly"&&/[^\d-]/.test(n))return;if(n){this.maxlength()&&(n=n.toString().substring(0,this.maxlength()));let t=this.parseValue(n);t!=null&&this.insert(e,t.toString())}}}allowMinusSign(){let e=this.min();return e==null||e<0}isMinusSign(e){return this._minusSign.test(e)||e==="-"?(this._minusSign.lastIndex=0,!0):!1}isDecimalSign(e){return this._decimal.test(e)?(this._decimal.lastIndex=0,!0):!1}isDecimalMode(){return this.mode==="decimal"}getDecimalCharIndexes(e){let n=e.search(this._decimal);this._decimal.lastIndex=0;let r=e.replace(this._prefix,"").trim().replace(/\s/g,"").replace(this._currency,"").search(this._decimal);return this._decimal.lastIndex=0,{decimalCharIndex:n,decimalCharIndexWithoutPrefix:r}}getCharIndexes(e){let n=e.search(this._decimal);this._decimal.lastIndex=0;let t=e.search(this._minusSign);this._minusSign.lastIndex=0;let r=e.search(this._suffix);this._suffix.lastIndex=0;let a=e.search(this._currency);return this._currency.lastIndex=0,{decimalCharIndex:n,minusCharIndex:t,suffixCharIndex:r,currencyCharIndex:a}}insert(e,n,t={isDecimalSign:!1,isMinusSign:!1}){let r=n.search(this._minusSign);if(this._minusSign.lastIndex=0,!this.allowMinusSign()&&r!==-1)return;let a=this.input?.nativeElement.selectionStart,s=this.input?.nativeElement.selectionEnd,p=this.input?.nativeElement.value.trim(),{decimalCharIndex:d,minusCharIndex:c,suffixCharIndex:_,currencyCharIndex:N}=this.getCharIndexes(p),g;if(t.isMinusSign)a===0&&(g=p,(c===-1||s!==0)&&(g=this.insertText(p,n,0,s)),this.updateValue(e,g,n,"insert"));else if(t.isDecimalSign)d>0&&a===d?this.updateValue(e,p,n,"insert"):d>a&&d<s?(g=this.insertText(p,n,a,s),this.updateValue(e,g,n,"insert")):d===-1&&this.maxFractionDigits&&(g=this.insertText(p,n,a,s),this.updateValue(e,g,n,"insert"));else{let B=this.numberFormat.resolvedOptions().maximumFractionDigits,C=a!==s?"range-insert":"insert";if(d>0&&a>d){if(a+n.length-(d+1)<=B){let E=N>=a?N-1:_>=a?_:p.length;g=p.slice(0,a)+n+p.slice(a+n.length,E)+p.slice(E),this.updateValue(e,g,n,C)}}else g=this.insertText(p,n,a,s),this.updateValue(e,g,n,C)}}insertText(e,n,t,r){if((n==="."?n:n.split(".")).length===2){let s=e.slice(t,r).search(this._decimal);return this._decimal.lastIndex=0,s>0?e.slice(0,t)+this.formatValue(n)+e.slice(r):e||this.formatValue(n)}else return r-t===e.length?this.formatValue(n):t===0?n+e.slice(r):r===e.length?e.slice(0,t)+n:e.slice(0,t)+n+e.slice(r)}deleteRange(e,n,t){let r;return t-n===e.length?r="":n===0?r=e.slice(t):t===e.length?r=e.slice(0,n):r=e.slice(0,n)+e.slice(t),r}initCursor(){let e=this.input?.nativeElement.selectionStart,n=this.input?.nativeElement.selectionEnd,t=this.input?.nativeElement.value,r=t.length,a=null,s=(this.prefixChar||"").length;t=t.replace(this._prefix,""),(e===n||e!==0||n<s)&&(e-=s);let p=t.charAt(e);if(this.isNumeralChar(p))return e+s;let d=e-1;for(;d>=0;)if(p=t.charAt(d),this.isNumeralChar(p)){a=d+s;break}else d--;if(a!==null)this.input?.nativeElement.setSelectionRange(a+1,a+1);else{for(d=e;d<r;)if(p=t.charAt(d),this.isNumeralChar(p)){a=d+s;break}else d++;a!==null&&this.input?.nativeElement.setSelectionRange(a,a)}return a||0}onInputClick(){let e=this.input?.nativeElement.value;!this.readonly&&e!==De()&&this.initCursor()}isNumeralChar(e){return e.length===1&&(this._numeral.test(e)||this._decimal.test(e)||this._group.test(e)||this._minusSign.test(e))?(this.resetRegex(),!0):!1}resetRegex(){this._numeral.lastIndex=0,this._decimal.lastIndex=0,this._group.lastIndex=0,this._minusSign.lastIndex=0}updateValue(e,n,t,r){let a=this.input?.nativeElement.value,s=null;n!=null&&(s=this.parseValue(n),s=!s&&!this.allowEmpty?0:s,this.updateInput(s,t,r,n),this.handleOnInput(e,a,s))}handleOnInput(e,n,t){this.isValueChanged(n,t)&&(this.input.nativeElement.value=this.formatValue(t),this.input?.nativeElement.setAttribute("aria-valuenow",t),this.updateModel(e,t),this.onInput.emit({originalEvent:e,value:t,formattedValue:n}))}isValueChanged(e,n){if(n===null&&e!==null)return!0;if(n!=null){let t=typeof e=="string"?this.parseValue(e):e;return n!==t}return!1}validateValue(e){if(e==="-"||e==null)return null;let n=this.min(),t=this.max();return n!=null&&e<n?this.min():t!=null&&e>t?t:e}updateInput(e,n,t,r){n=n||"";let a=this.input?.nativeElement.value,s=this.formatValue(e),p=a.length;if(s!==r&&(s=this.concatValues(s,r)),p===0){this.input.nativeElement.value=s,this.input.nativeElement.setSelectionRange(0,0);let c=this.initCursor()+n.length;this.input.nativeElement.setSelectionRange(c,c)}else{let d=this.input.nativeElement.selectionStart,c=this.input.nativeElement.selectionEnd,_=this.maxlength();if(_&&s.length>_&&(s=s.slice(0,_),d=Math.min(d,_),c=Math.min(c,_)),_&&_<s.length)return;this.input.nativeElement.value=s;let N=s.length;if(t==="range-insert"){let g=this.parseValue((a||"").slice(0,d)),C=(g!==null?g.toString():"").split("").join(`(${this.groupChar})?`),E=new RegExp(C,"g");E.test(s);let Je=n.split("").join(`(${this.groupChar})?`),ge=new RegExp(Je,"g");ge.test(s.slice(E.lastIndex)),c=E.lastIndex+ge.lastIndex,this.input.nativeElement.setSelectionRange(c,c)}else if(N===p)t==="insert"||t==="delete-back-single"?this.input.nativeElement.setSelectionRange(c+1,c+1):t==="delete-single"?this.input.nativeElement.setSelectionRange(c-1,c-1):(t==="delete-range"||t==="spin")&&this.input.nativeElement.setSelectionRange(c,c);else if(t==="delete-back-single"){let g=a.charAt(c-1),B=a.charAt(c),C=p-N,E=this._group.test(B);E&&C===1?c+=1:!E&&this.isNumeralChar(g)&&(c+=-1*C+1),this._group.lastIndex=0,this.input.nativeElement.setSelectionRange(c,c)}else if(a==="-"&&t==="insert"){this.input.nativeElement.setSelectionRange(0,0);let B=this.initCursor()+n.length+1;this.input.nativeElement.setSelectionRange(B,B)}else c=c+(N-p),this.input.nativeElement.setSelectionRange(c,c)}this.input.nativeElement.setAttribute("aria-valuenow",e)}concatValues(e,n){if(e&&n){let t=n.search(this._decimal);return this._decimal.lastIndex=0,this.suffixChar?t!==-1?e.replace(this.suffixChar,"").split(this._decimal)[0]+n.replace(this.suffixChar,"").slice(t)+this.suffixChar:e:t!==-1?e.split(this._decimal)[0]+n.slice(t):e}return e}getDecimalLength(e){if(e){let n=e.split(this._decimal);if(n.length===2)return n[1].replace(this._suffix,"").trim().replace(/\s/g,"").replace(this._currency,"").length}return 0}onInputFocus(e){this.focused=!0,this.onFocus.emit(e)}onInputBlur(e){this.focused=!1;let n=this.validateValue(this.parseValue(this.input.nativeElement.value)),t=n?.toString();this.input.nativeElement.value=this.formatValue(t),this.input.nativeElement.setAttribute("aria-valuenow",t),this.updateModel(e,n),this.onModelTouched(),this.onBlur.emit(e)}formattedValue(){let e=!this.value&&!this.allowEmpty?0:this.value;return this.formatValue(e)}updateModel(e,n){let t=this.ngControl?.control?.updateOn==="blur";this.value!==n?(this.value=n,t&&this.focused||this.onModelChange(n)):t&&this.onModelChange(n)}writeControlValue(e,n){this.value=e&&Number(e),n(e),this.cd.markForCheck()}clearTimer(){this.timer&&clearInterval(this.timer)}get dataP(){return this.cn({invalid:this.invalid(),disabled:this.$disabled(),focus:this.focused,fluid:this.hasFluid,filled:this.$variant()==="filled",empty:!this.$filled(),[this.size()]:this.size(),[this.buttonLayout]:this.showButtons&&this.buttonLayout})}static \u0275fac=function(n){return new(n||i)(xe(be))};static \u0275cmp=P({type:i,selectors:[["p-inputNumber"],["p-inputnumber"],["p-input-number"]],contentQueries:function(n,t,r){if(n&1&&ye(r,lt,4)(r,pt,4)(r,ct,4)(r,Se,4),n&2){let a;K(a=q())&&(t.clearIconTemplate=a.first),K(a=q())&&(t.incrementButtonIconTemplate=a.first),K(a=q())&&(t.decrementButtonIconTemplate=a.first),K(a=q())&&(t.templates=a)}},viewQuery:function(n,t){if(n&1&&ve(dt,5),n&2){let r;K(r=q())&&(t.input=r.first)}},hostVars:3,hostBindings:function(n,t){n&2&&(A("data-p",t.dataP),I(t.cn(t.cx("root"),t.styleClass)))},inputs:{showButtons:[2,"showButtons","showButtons",v],format:[2,"format","format",v],buttonLayout:"buttonLayout",inputId:"inputId",styleClass:"styleClass",placeholder:"placeholder",tabindex:[2,"tabindex","tabindex",ie],title:"title",ariaLabelledBy:"ariaLabelledBy",ariaDescribedBy:"ariaDescribedBy",ariaLabel:"ariaLabel",ariaRequired:[2,"ariaRequired","ariaRequired",v],autocomplete:"autocomplete",incrementButtonClass:"incrementButtonClass",decrementButtonClass:"decrementButtonClass",incrementButtonIcon:"incrementButtonIcon",decrementButtonIcon:"decrementButtonIcon",readonly:[2,"readonly","readonly",v],allowEmpty:[2,"allowEmpty","allowEmpty",v],locale:"locale",localeMatcher:"localeMatcher",mode:"mode",currency:"currency",currencyDisplay:"currencyDisplay",useGrouping:[2,"useGrouping","useGrouping",v],minFractionDigits:[2,"minFractionDigits","minFractionDigits",e=>ie(e,void 0)],maxFractionDigits:[2,"maxFractionDigits","maxFractionDigits",e=>ie(e,void 0)],prefix:"prefix",suffix:"suffix",inputStyle:"inputStyle",inputStyleClass:"inputStyleClass",showClear:[2,"showClear","showClear",v],autofocus:[2,"autofocus","autofocus",v]},outputs:{onInput:"onInput",onFocus:"onFocus",onBlur:"onBlur",onKeyDown:"onKeyDown",onClear:"onClear"},features:[L([Gt,Oe,{provide:Ge,useExisting:i},{provide:ae,useExisting:i}]),te([S]),M],decls:6,vars:38,consts:[["input",""],["pInputText","","role","spinbutton","inputmode","decimal",3,"input","keydown","keypress","paste","click","focus","blur","value","ngStyle","variant","invalid","pSize","pt","unstyled","pAutoFocus","fluid"],[4,"ngIf"],[3,"pBind","class",4,"ngIf"],["type","button","tabindex","-1",3,"pBind","class","mousedown","mouseup","mouseleave","keydown","keyup",4,"ngIf"],["data-p-icon","times",3,"pBind","class","click",4,"ngIf"],[3,"pBind","class","click",4,"ngIf"],["data-p-icon","times",3,"click","pBind"],[3,"click","pBind"],[4,"ngTemplateOutlet"],[3,"pBind"],["type","button","tabindex","-1",3,"mousedown","mouseup","mouseleave","keydown","keyup","pBind"],[3,"pBind","ngClass",4,"ngIf"],[3,"pBind","ngClass"],["data-p-icon","angle-up",3,"pBind",4,"ngIf"],["data-p-icon","angle-up",3,"pBind"],["data-p-icon","angle-down",3,"pBind",4,"ngIf"],["data-p-icon","angle-down",3,"pBind"]],template:function(n,t){n&1&&(R(0,"input",1,0),y("input",function(a){return t.onUserInput(a)})("keydown",function(a){return t.onInputKeyDown(a)})("keypress",function(a){return t.onInputKeyPress(a)})("paste",function(a){return t.onPaste(a)})("click",function(){return t.onInputClick()})("focus",function(a){return t.onInputFocus(a)})("blur",function(a){return t.onInputBlur(a)}),F(),b(2,bt,3,2,"ng-container",2)(3,Dt,7,20,"span",3)(4,At,3,8,"button",4)(5,zt,3,8,"button",4)),n&2&&(I(t.cn(t.cx("pcInputText"),t.inputStyleClass)),l("value",t.formattedValue())("ngStyle",t.inputStyle)("variant",t.$variant())("invalid",t.invalid())("pSize",t.size())("pt",t.ptm("pcInputText"))("unstyled",t.unstyled())("pAutoFocus",t.autofocus)("fluid",t.hasFluid),A("id",t.inputId)("aria-valuemin",t.min())("aria-valuemax",t.max())("aria-valuenow",t.value)("placeholder",t.placeholder)("aria-label",t.ariaLabel)("aria-labelledby",t.ariaLabelledBy)("aria-describedby",t.ariaDescribedBy)("title",t.title)("size",t.inputSize())("name",t.name())("autocomplete",t.autocomplete)("maxlength",t.maxlength())("minlength",t.minlength())("tabindex",t.tabindex)("aria-required",t.ariaRequired)("min",t.min())("max",t.max())("step",t.step()??1)("required",t.required()?"":void 0)("readonly",t.readonly?"":void 0)("disabled",t.$disabled()?"":void 0)("data-p",t.dataP),m(2),l("ngIf",t.buttonLayout!="vertical"&&t.showClear&&t.value),m(),l("ngIf",t.showButtons&&t.buttonLayout==="stacked"),m(),l("ngIf",t.showButtons&&t.buttonLayout!=="stacked"),m(),l("ngIf",t.showButtons&&t.buttonLayout!=="stacked"))},dependencies:[Ee,we,Ce,Be,Te,Re,ke,Ve,ze,$e,re,Ne,S],encapsulation:2,changeDetection:0})}return i})(),An=(()=>{class i{static \u0275fac=function(n){return new(n||i)};static \u0275mod=de({type:i});static \u0275inj=pe({imports:[He,re,re]})}return i})();var je=`
    .p-textarea {
        font-family: inherit;
        font-feature-settings: inherit;
        font-size: 1rem;
        color: dt('textarea.color');
        background: dt('textarea.background');
        padding-block: dt('textarea.padding.y');
        padding-inline: dt('textarea.padding.x');
        border: 1px solid dt('textarea.border.color');
        transition:
            background dt('textarea.transition.duration'),
            color dt('textarea.transition.duration'),
            border-color dt('textarea.transition.duration'),
            outline-color dt('textarea.transition.duration'),
            box-shadow dt('textarea.transition.duration');
        appearance: none;
        border-radius: dt('textarea.border.radius');
        outline-color: transparent;
        box-shadow: dt('textarea.shadow');
    }

    .p-textarea:enabled:hover {
        border-color: dt('textarea.hover.border.color');
    }

    .p-textarea:enabled:focus {
        border-color: dt('textarea.focus.border.color');
        box-shadow: dt('textarea.focus.ring.shadow');
        outline: dt('textarea.focus.ring.width') dt('textarea.focus.ring.style') dt('textarea.focus.ring.color');
        outline-offset: dt('textarea.focus.ring.offset');
    }

    .p-textarea.p-invalid {
        border-color: dt('textarea.invalid.border.color');
    }

    .p-textarea.p-variant-filled {
        background: dt('textarea.filled.background');
    }

    .p-textarea.p-variant-filled:enabled:hover {
        background: dt('textarea.filled.hover.background');
    }

    .p-textarea.p-variant-filled:enabled:focus {
        background: dt('textarea.filled.focus.background');
    }

    .p-textarea:disabled {
        opacity: 1;
        background: dt('textarea.disabled.background');
        color: dt('textarea.disabled.color');
    }

    .p-textarea::placeholder {
        color: dt('textarea.placeholder.color');
    }

    .p-textarea.p-invalid::placeholder {
        color: dt('textarea.invalid.placeholder.color');
    }

    .p-textarea-fluid {
        width: 100%;
    }

    .p-textarea-resizable {
        overflow: hidden;
        resize: none;
    }

    .p-textarea-sm {
        font-size: dt('textarea.sm.font.size');
        padding-block: dt('textarea.sm.padding.y');
        padding-inline: dt('textarea.sm.padding.x');
    }

    .p-textarea-lg {
        font-size: dt('textarea.lg.font.size');
        padding-block: dt('textarea.lg.padding.y');
        padding-inline: dt('textarea.lg.padding.x');
    }
`;var Ht=`
    ${je}

    /* For PrimeNG */
    .p-textarea.ng-invalid.ng-dirty {
        border-color: dt('textarea.invalid.border.color');
    }
    .p-textarea.ng-invalid.ng-dirty::placeholder {
        color: dt('textarea.invalid.placeholder.color');
    }
`,jt={root:({instance:i})=>["p-textarea p-component",{"p-filled":i.$filled(),"p-textarea-resizable ":i.autoResize,"p-variant-filled":i.$variant()==="filled","p-textarea-fluid":i.hasFluid,"p-inputfield-sm p-textarea-sm":i.pSize==="small","p-textarea-lg p-inputfield-lg":i.pSize==="large","p-invalid":i.invalid()}]},Ke=(()=>{class i extends oe{name="textarea";style=Ht;classes=jt;static \u0275fac=(()=>{let e;return function(t){return(e||(e=k(i)))(t||i)}})();static \u0275prov=X({token:i,factory:i.\u0275fac})}return i})();var qe=new Z("TEXTAREA_INSTANCE"),Zn=(()=>{class i extends Ae{componentName="Textarea";bindDirectiveInstance=x(S,{self:!0});$pcTextarea=x(qe,{optional:!0,skipSelf:!0})??void 0;pTextareaPT=U();pTextareaUnstyled=U();autoResize;pSize;variant=U();fluid=U(void 0,{transform:v});invalid=U(void 0,{transform:v});$variant=Ie(()=>this.variant()||this.config.inputStyle()||this.config.inputVariant());onResize=new V;ngControlSubscription;_componentStyle=x(Ke);ngControl=x(ue,{optional:!0,self:!0});pcFluid=x(Me,{optional:!0,host:!0,skipSelf:!0});get hasFluid(){return this.fluid()??!!this.pcFluid}constructor(){super(),ce(()=>{let e=this.pTextareaPT();e&&this.directivePT.set(e)}),ce(()=>{this.pTextareaUnstyled()&&this.directiveUnstyled.set(this.pTextareaUnstyled())})}onInit(){this.ngControl&&(this.ngControlSubscription=this.ngControl.valueChanges.subscribe(()=>{this.updateState()}))}onAfterViewInit(){this.autoResize&&this.resize(),this.cd.detectChanges()}onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptms(["host","root"])),this.autoResize&&this.resize(),this.writeModelValue(this.ngControl?.value??this.el.nativeElement.value)}onInput(e){this.writeModelValue(e.target?.value),this.updateState()}resize(e){this.el.nativeElement.style.height="auto",this.el.nativeElement.style.height=this.el.nativeElement.scrollHeight+"px",parseFloat(this.el.nativeElement.style.height)>=parseFloat(this.el.nativeElement.style.maxHeight)?(this.el.nativeElement.style.overflowY="scroll",this.el.nativeElement.style.height=this.el.nativeElement.style.maxHeight):this.el.nativeElement.style.overflow="hidden",this.onResize.emit(e||{})}updateState(){this.autoResize&&this.resize()}onDestroy(){this.ngControlSubscription&&this.ngControlSubscription.unsubscribe()}static \u0275fac=function(n){return new(n||i)};static \u0275dir=O({type:i,selectors:[["","pTextarea",""],["","pInputTextarea",""]],hostVars:2,hostBindings:function(n,t){n&1&&y("input",function(a){return t.onInput(a)}),n&2&&I(t.cx("root"))},inputs:{pTextareaPT:[1,"pTextareaPT"],pTextareaUnstyled:[1,"pTextareaUnstyled"],autoResize:[2,"autoResize","autoResize",v],pSize:"pSize",variant:[1,"variant"],fluid:[1,"fluid"],invalid:[1,"invalid"]},outputs:{onResize:"onResize"},features:[L([Ke,{provide:qe,useExisting:i},{provide:ae,useExisting:i}]),te([S]),M]})}return i})();var Kt=/^-?\d*\.?\d*$/,Qe=class i{constructor(){this.el=x(ee).nativeElement;this.lastText="";this.onChange=()=>{};this.onTouched=()=>{}}writeValue(o){this.setText(o==null?"":String(o))}registerOnChange(o){this.onChange=o}registerOnTouched(o){this.onTouched=o}setDisabledState(o){this.el.disabled=o}onInput(){let o=this.el.value.replace(",",".");if(!Kt.test(o)){this.setText(this.lastText);return}this.setText(o),this.onChange(this.parsed())}onBlur(){let o=this.parsed();this.setText(o===null?"":String(o)),this.onTouched()}parsed(){let o=Number.parseFloat(this.lastText);return Number.isFinite(o)?o:null}setText(o){this.lastText=o,this.el.value=o}static{this.\u0275fac=function(e){return new(e||i)}}static{this.\u0275dir=O({type:i,selectors:[["input","appDecimalInput",""]],hostAttrs:["inputmode","decimal"],hostBindings:function(e,n){e&1&&y("input",function(){return n.onInput()})("blur",function(){return n.onBlur()})},features:[L([{provide:Q,useExisting:z(()=>i),multi:!0}])]})}};var qt=320,Ye=class i{constructor(){this.type=U("",{alias:"appStructuredInput"});this.el=x(ee).nativeElement;this.structured=!1;this.width=0;this.onChange=()=>{};this.onTouched=()=>{};let o=new ResizeObserver(()=>{this.el.offsetWidth!==this.width&&(this.width=this.el.offsetWidth,this.fitHeight())});o.observe(this.el),x(_e).onDestroy(()=>o.disconnect())}writeValue(o){this.structured=w(o),this.el.value=Ue(o,this.type()),this.el.classList.toggle("shng-secret-text",fe(o)),this.fitHeight()}registerOnChange(o){this.onChange=o}registerOnTouched(o){this.onTouched=o}setDisabledState(o){this.el.disabled=o}onInput(){this.fitHeight(),this.onChange(he(this.el.value,this.type(),this.structured))}fitHeight(){let{style:o,offsetHeight:e,clientHeight:n}=this.el,t=e-n;o.height="auto",o.height=`${Math.min(this.el.scrollHeight+t,qt)}px`}static{this.\u0275fac=function(e){return new(e||i)}}static{this.\u0275dir=O({type:i,selectors:[["textarea","appStructuredInput",""]],hostAttrs:["rows","1","spellcheck","false",1,"shng-structured-text"],hostBindings:function(e,n){e&1&&y("input",function(){return n.onInput()})("blur",function(){return n.onTouched()})},inputs:{type:[1,"appStructuredInput","type"]},features:[L([{provide:Q,useExisting:z(()=>i),multi:!0}])]})}};export{$e as a,ze as b,Qt as c,Yt as d,Jt as e,$ as f,nt as g,w as h,Le as i,it as j,rt as k,fe as l,Ue as m,he as n,ot as o,en as p,tn as q,He as r,An as s,Zn as t,Qe as u,Ye as v};
