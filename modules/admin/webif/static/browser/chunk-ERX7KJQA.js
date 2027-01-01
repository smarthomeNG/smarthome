import{a as ze}from"./chunk-AWLCQYBS.js";import{a as $e}from"./chunk-WPX5WWQA.js";import{a as Ze,c as Ue,d as Ge,g as $}from"./chunk-24I6NVT5.js";import{E as Je,G as We,d as je,e as Le}from"./chunk-C7TBLGUC.js";import{Ca as se,Da as A,Ha as Ve,J as Re,La as Fe,Ma as ae,Pa as He,Ra as Pe,Sa as re,Ta as B,Va as P,j as Oe,k as De,l as Be,n as Ne,q as ie}from"./chunk-DZRFJ5D5.js";import{$ as C,Bb as I,Cb as k,Hb as r,I as ue,Ib as w,Jb as v,K as he,Kb as g,L as ge,Lb as E,Mb as M,Nb as S,Ob as ye,P as fe,Pb as Te,Pc as Ae,Qb as q,Rb as ee,Sb as j,Sc as oe,Tc as F,Vb as L,X as f,Xb as l,Y as Q,Ya as c,_ as N,_b as xe,a as G,aa as m,ac as R,ad as H,bc as V,bd as D,fb as ve,ga as y,ha as T,ia as u,ic as Ie,jc as p,k as ce,ka as be,kb as b,kc as te,lb as K,lc as ke,mc as Ee,na as Y,o as de,oa as _e,ob as Ce,p as J,pb as _,q as pe,qb as O,ra as X,ua as we,v as W,wa as x,wc as ne,x as me,yb as d,yc as Me,zc as Se}from"./chunk-6ZTRSOEU.js";var le=new N("JWT_OPTIONS"),z=(()=>{class t{constructor(e=null){this.tokenGetter=e&&e.tokenGetter||function(){}}urlBase64Decode(e){let o=e.replace(/-/g,"+").replace(/_/g,"/");switch(o.length%4){case 0:break;case 2:{o+="==";break}case 3:{o+="=";break}default:throw new Error("Illegal base64url string!")}return this.b64DecodeUnicode(o)}b64decode(e){let o="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=",n="";if(e=String(e).replace(/=+$/,""),e.length%4===1)throw new Error("'atob' failed: The string to be decoded is not correctly encoded.");for(let s=0,a,h,et=0;h=e.charAt(et++);~h&&(a=s%4?a*64+h:h,s++%4)?n+=String.fromCharCode(255&a>>(-2*s&6)):0)h=o.indexOf(h);return n}b64DecodeUnicode(e){return decodeURIComponent(Array.prototype.map.call(this.b64decode(e),o=>"%"+("00"+o.charCodeAt(0).toString(16)).slice(-2)).join(""))}decodeToken(e=this.tokenGetter()){if(!e||e==="")return null;let o=e.split(".");if(o.length!==3)throw new Error("The inspected token doesn't appear to be a JWT. Check to make sure it has three parts and see https://jwt.io for more.");let n=this.urlBase64Decode(o[1]);if(!n)throw new Error("Cannot decode the token.");return JSON.parse(n)}getTokenExpirationDate(e=this.tokenGetter()){let o;if(o=this.decodeToken(e),!o||!o.hasOwnProperty("exp"))return null;let n=new Date(0);return n.setUTCSeconds(o.exp),n}isTokenExpired(e=this.tokenGetter(),o){if(!e||e==="")return!0;let n=this.getTokenExpirationDate(e);return o=o||0,n===null?!1:!(n.valueOf()>new Date().valueOf()+o*1e3)}getAuthScheme(e,o){return typeof e=="function"?e(o):e}}return t.\u0275fac=function(e){return new(e||t)(C(le))},t.\u0275prov=f({token:t,factory:t.\u0275fac}),t})(),tt=(()=>{class t{constructor(e,o,n){this.jwtHelper=o,this.document=n,this.standardPorts=["80","443"],this.tokenGetter=e.tokenGetter,this.headerName=e.headerName||"Authorization",this.authScheme=e.authScheme||e.authScheme===""?e.authScheme:"Bearer ",this.allowedDomains=e.allowedDomains||[],this.disallowedRoutes=e.disallowedRoutes||[],this.throwNoTokenError=e.throwNoTokenError||!1,this.skipWhenExpired=e.skipWhenExpired}isAllowedDomain(e){let o=new URL(e.url,this.document.location.origin);if(o.host===this.document.location.host)return!0;let n=`${o.hostname}${o.port&&!this.standardPorts.includes(o.port)?":"+o.port:""}`;return this.allowedDomains.findIndex(s=>typeof s=="string"?s===n:s instanceof RegExp?s.test(n):!1)>-1}isDisallowedRoute(e){let o=new URL(e.url,this.document.location.origin);return this.disallowedRoutes.findIndex(n=>{if(typeof n=="string"){let s=new URL(n,this.document.location.origin);return s.hostname===o.hostname&&s.pathname===o.pathname}return n instanceof RegExp?n.test(e.url):!1})>-1}handleInterception(e,o,n){let s=this.jwtHelper.getAuthScheme(this.authScheme,o),a=!1;if(!e&&this.throwNoTokenError)throw new Error("Could not get token from tokenGetter function.");return this.skipWhenExpired&&(a=e?this.jwtHelper.isTokenExpired(e):!0),e&&a&&this.skipWhenExpired?o=o.clone():e&&(o=o.clone({setHeaders:{[this.headerName]:`${s}${e}`}})),n.handle(o)}intercept(e,o){if(!this.isAllowedDomain(e)||this.isDisallowedRoute(e))return o.handle(e);let n=this.tokenGetter(e);return n instanceof Promise?de(n).pipe(me(s=>this.handleInterception(s,e,o))):this.handleInterception(n,e,o)}}return t.\u0275fac=function(e){return new(e||t)(C(le),C(z),C(be))},t.\u0275prov=f({token:t,factory:t.\u0275fac}),t})(),Vt=(()=>{class t{constructor(e){if(e)throw new Error("JwtModule is already loaded. It should only be imported in your application's main module.")}static forRoot(e){return{ngModule:t,providers:[{provide:je,useClass:tt,multi:!0},e.jwtOptionsProvider||{provide:le,useValue:e.config},z]}}}return t.\u0275fac=function(e){return new(e||t)(C(t,12))},t.\u0275mod=K({type:t}),t.\u0275inj=Q({}),t})();var nt=["data-p-icon","exclamation-triangle"],Qe=(()=>{class t extends P{pathId;onInit(){this.pathId="url(#"+A()+")"}static \u0275fac=(()=>{let e;return function(n){return(e||(e=x(t)))(n||t)}})();static \u0275cmp=b({type:t,selectors:[["","data-p-icon","exclamation-triangle"]],features:[_],attrs:nt,decls:7,vars:2,consts:[["d","M13.4018 13.1893H0.598161C0.49329 13.189 0.390283 13.1615 0.299143 13.1097C0.208003 13.0578 0.131826 12.9832 0.0780112 12.8932C0.0268539 12.8015 0 12.6982 0 12.5931C0 12.4881 0.0268539 12.3848 0.0780112 12.293L6.47985 1.08982C6.53679 1.00399 6.61408 0.933574 6.70484 0.884867C6.7956 0.836159 6.897 0.810669 7 0.810669C7.103 0.810669 7.2044 0.836159 7.29516 0.884867C7.38592 0.933574 7.46321 1.00399 7.52015 1.08982L13.922 12.293C13.9731 12.3848 14 12.4881 14 12.5931C14 12.6982 13.9731 12.8015 13.922 12.8932C13.8682 12.9832 13.792 13.0578 13.7009 13.1097C13.6097 13.1615 13.5067 13.189 13.4018 13.1893ZM1.63046 11.989H12.3695L7 2.59425L1.63046 11.989Z","fill","currentColor"],["d","M6.99996 8.78801C6.84143 8.78594 6.68997 8.72204 6.57787 8.60993C6.46576 8.49782 6.40186 8.34637 6.39979 8.18784V5.38703C6.39979 5.22786 6.46302 5.0752 6.57557 4.96265C6.68813 4.85009 6.84078 4.78686 6.99996 4.78686C7.15914 4.78686 7.31179 4.85009 7.42435 4.96265C7.5369 5.0752 7.60013 5.22786 7.60013 5.38703V8.18784C7.59806 8.34637 7.53416 8.49782 7.42205 8.60993C7.30995 8.72204 7.15849 8.78594 6.99996 8.78801Z","fill","currentColor"],["d","M6.99996 11.1887C6.84143 11.1866 6.68997 11.1227 6.57787 11.0106C6.46576 10.8985 6.40186 10.7471 6.39979 10.5885V10.1884C6.39979 10.0292 6.46302 9.87658 6.57557 9.76403C6.68813 9.65147 6.84078 9.58824 6.99996 9.58824C7.15914 9.58824 7.31179 9.65147 7.42435 9.76403C7.5369 9.87658 7.60013 10.0292 7.60013 10.1884V10.5885C7.59806 10.7471 7.53416 10.8985 7.42205 11.0106C7.30995 11.1227 7.15849 11.1866 6.99996 11.1887Z","fill","currentColor"],[3,"id"],["width","14","height","14","fill","white"]],template:function(o,n){o&1&&(u(),E(0,"g"),S(1,"path",0)(2,"path",1)(3,"path",2),M(),E(4,"defs")(5,"clipPath",3),S(6,"rect",4),M()()),o&2&&(d("clip-path",n.pathId),c(5),j("id",n.pathId))},encapsulation:2})}return t})();var ot=["data-p-icon","info-circle"],Ye=(()=>{class t extends P{pathId;onInit(){this.pathId="url(#"+A()+")"}static \u0275fac=(()=>{let e;return function(n){return(e||(e=x(t)))(n||t)}})();static \u0275cmp=b({type:t,selectors:[["","data-p-icon","info-circle"]],features:[_],attrs:ot,decls:5,vars:2,consts:[["fill-rule","evenodd","clip-rule","evenodd","d","M3.11101 12.8203C4.26215 13.5895 5.61553 14 7 14C8.85652 14 10.637 13.2625 11.9497 11.9497C13.2625 10.637 14 8.85652 14 7C14 5.61553 13.5895 4.26215 12.8203 3.11101C12.0511 1.95987 10.9579 1.06266 9.67879 0.532846C8.3997 0.00303296 6.99224 -0.13559 5.63437 0.134506C4.2765 0.404603 3.02922 1.07129 2.05026 2.05026C1.07129 3.02922 0.404603 4.2765 0.134506 5.63437C-0.13559 6.99224 0.00303296 8.3997 0.532846 9.67879C1.06266 10.9579 1.95987 12.0511 3.11101 12.8203ZM3.75918 2.14976C4.71846 1.50879 5.84628 1.16667 7 1.16667C8.5471 1.16667 10.0308 1.78125 11.1248 2.87521C12.2188 3.96918 12.8333 5.45291 12.8333 7C12.8333 8.15373 12.4912 9.28154 11.8502 10.2408C11.2093 11.2001 10.2982 11.9478 9.23232 12.3893C8.16642 12.8308 6.99353 12.9463 5.86198 12.7212C4.73042 12.4962 3.69102 11.9406 2.87521 11.1248C2.05941 10.309 1.50384 9.26958 1.27876 8.13803C1.05367 7.00647 1.16919 5.83358 1.61071 4.76768C2.05222 3.70178 2.79989 2.79074 3.75918 2.14976ZM7.00002 4.8611C6.84594 4.85908 6.69873 4.79698 6.58977 4.68801C6.48081 4.57905 6.4187 4.43185 6.41669 4.27776V3.88888C6.41669 3.73417 6.47815 3.58579 6.58754 3.4764C6.69694 3.367 6.84531 3.30554 7.00002 3.30554C7.15473 3.30554 7.3031 3.367 7.4125 3.4764C7.52189 3.58579 7.58335 3.73417 7.58335 3.88888V4.27776C7.58134 4.43185 7.51923 4.57905 7.41027 4.68801C7.30131 4.79698 7.1541 4.85908 7.00002 4.8611ZM7.00002 10.6945C6.84594 10.6925 6.69873 10.6304 6.58977 10.5214C6.48081 10.4124 6.4187 10.2652 6.41669 10.1111V6.22225C6.41669 6.06754 6.47815 5.91917 6.58754 5.80977C6.69694 5.70037 6.84531 5.63892 7.00002 5.63892C7.15473 5.63892 7.3031 5.70037 7.4125 5.80977C7.52189 5.91917 7.58335 6.06754 7.58335 6.22225V10.1111C7.58134 10.2652 7.51923 10.4124 7.41027 10.5214C7.30131 10.6304 7.1541 10.6925 7.00002 10.6945Z","fill","currentColor"],[3,"id"],["width","14","height","14","fill","white"]],template:function(o,n){o&1&&(u(),E(0,"g"),S(1,"path",0),M(),E(2,"defs")(3,"clipPath",1),S(4,"rect",2),M()()),o&2&&(d("clip-path",n.pathId),c(3),j("id",n.pathId))},encapsulation:2})}return t})();var Xe=`
    .p-toast {
        width: dt('toast.width');
        white-space: pre-line;
        word-break: break-word;
    }

    .p-toast-message {
        margin: 0 0 1rem 0;
        display: grid;
        grid-template-rows: 1fr;
    }

    .p-toast-message-icon {
        flex-shrink: 0;
        font-size: dt('toast.icon.size');
        width: dt('toast.icon.size');
        height: dt('toast.icon.size');
    }

    .p-toast-message-content {
        display: flex;
        align-items: flex-start;
        padding: dt('toast.content.padding');
        gap: dt('toast.content.gap');
        min-height: 0;
        overflow: hidden;
        transition: padding 250ms ease-in;
    }

    .p-toast-message-text {
        flex: 1 1 auto;
        display: flex;
        flex-direction: column;
        gap: dt('toast.text.gap');
    }

    .p-toast-summary {
        font-weight: dt('toast.summary.font.weight');
        font-size: dt('toast.summary.font.size');
    }

    .p-toast-detail {
        font-weight: dt('toast.detail.font.weight');
        font-size: dt('toast.detail.font.size');
    }

    .p-toast-close-button {
        display: flex;
        align-items: center;
        justify-content: center;
        overflow: hidden;
        position: relative;
        cursor: pointer;
        background: transparent;
        transition:
            background dt('toast.transition.duration'),
            color dt('toast.transition.duration'),
            outline-color dt('toast.transition.duration'),
            box-shadow dt('toast.transition.duration');
        outline-color: transparent;
        color: inherit;
        width: dt('toast.close.button.width');
        height: dt('toast.close.button.height');
        border-radius: dt('toast.close.button.border.radius');
        margin: -25% 0 0 0;
        right: -25%;
        padding: 0;
        border: none;
        user-select: none;
    }

    .p-toast-close-button:dir(rtl) {
        margin: -25% 0 0 auto;
        left: -25%;
        right: auto;
    }

    .p-toast-message-info,
    .p-toast-message-success,
    .p-toast-message-warn,
    .p-toast-message-error,
    .p-toast-message-secondary,
    .p-toast-message-contrast {
        border-width: dt('toast.border.width');
        border-style: solid;
        backdrop-filter: blur(dt('toast.blur'));
        border-radius: dt('toast.border.radius');
    }

    .p-toast-close-icon {
        font-size: dt('toast.close.icon.size');
        width: dt('toast.close.icon.size');
        height: dt('toast.close.icon.size');
    }

    .p-toast-close-button:focus-visible {
        outline-width: dt('focus.ring.width');
        outline-style: dt('focus.ring.style');
        outline-offset: dt('focus.ring.offset');
    }

    .p-toast-message-info {
        background: dt('toast.info.background');
        border-color: dt('toast.info.border.color');
        color: dt('toast.info.color');
        box-shadow: dt('toast.info.shadow');
    }

    .p-toast-message-info .p-toast-detail {
        color: dt('toast.info.detail.color');
    }

    .p-toast-message-info .p-toast-close-button:focus-visible {
        outline-color: dt('toast.info.close.button.focus.ring.color');
        box-shadow: dt('toast.info.close.button.focus.ring.shadow');
    }

    .p-toast-message-info .p-toast-close-button:hover {
        background: dt('toast.info.close.button.hover.background');
    }

    .p-toast-message-success {
        background: dt('toast.success.background');
        border-color: dt('toast.success.border.color');
        color: dt('toast.success.color');
        box-shadow: dt('toast.success.shadow');
    }

    .p-toast-message-success .p-toast-detail {
        color: dt('toast.success.detail.color');
    }

    .p-toast-message-success .p-toast-close-button:focus-visible {
        outline-color: dt('toast.success.close.button.focus.ring.color');
        box-shadow: dt('toast.success.close.button.focus.ring.shadow');
    }

    .p-toast-message-success .p-toast-close-button:hover {
        background: dt('toast.success.close.button.hover.background');
    }

    .p-toast-message-warn {
        background: dt('toast.warn.background');
        border-color: dt('toast.warn.border.color');
        color: dt('toast.warn.color');
        box-shadow: dt('toast.warn.shadow');
    }

    .p-toast-message-warn .p-toast-detail {
        color: dt('toast.warn.detail.color');
    }

    .p-toast-message-warn .p-toast-close-button:focus-visible {
        outline-color: dt('toast.warn.close.button.focus.ring.color');
        box-shadow: dt('toast.warn.close.button.focus.ring.shadow');
    }

    .p-toast-message-warn .p-toast-close-button:hover {
        background: dt('toast.warn.close.button.hover.background');
    }

    .p-toast-message-error {
        background: dt('toast.error.background');
        border-color: dt('toast.error.border.color');
        color: dt('toast.error.color');
        box-shadow: dt('toast.error.shadow');
    }

    .p-toast-message-error .p-toast-detail {
        color: dt('toast.error.detail.color');
    }

    .p-toast-message-error .p-toast-close-button:focus-visible {
        outline-color: dt('toast.error.close.button.focus.ring.color');
        box-shadow: dt('toast.error.close.button.focus.ring.shadow');
    }

    .p-toast-message-error .p-toast-close-button:hover {
        background: dt('toast.error.close.button.hover.background');
    }

    .p-toast-message-secondary {
        background: dt('toast.secondary.background');
        border-color: dt('toast.secondary.border.color');
        color: dt('toast.secondary.color');
        box-shadow: dt('toast.secondary.shadow');
    }

    .p-toast-message-secondary .p-toast-detail {
        color: dt('toast.secondary.detail.color');
    }

    .p-toast-message-secondary .p-toast-close-button:focus-visible {
        outline-color: dt('toast.secondary.close.button.focus.ring.color');
        box-shadow: dt('toast.secondary.close.button.focus.ring.shadow');
    }

    .p-toast-message-secondary .p-toast-close-button:hover {
        background: dt('toast.secondary.close.button.hover.background');
    }

    .p-toast-message-contrast {
        background: dt('toast.contrast.background');
        border-color: dt('toast.contrast.border.color');
        color: dt('toast.contrast.color');
        box-shadow: dt('toast.contrast.shadow');
    }
    
    .p-toast-message-contrast .p-toast-detail {
        color: dt('toast.contrast.detail.color');
    }

    .p-toast-message-contrast .p-toast-close-button:focus-visible {
        outline-color: dt('toast.contrast.close.button.focus.ring.color');
        box-shadow: dt('toast.contrast.close.button.focus.ring.shadow');
    }

    .p-toast-message-contrast .p-toast-close-button:hover {
        background: dt('toast.contrast.close.button.hover.background');
    }

    .p-toast-top-center {
        transform: translateX(-50%);
    }

    .p-toast-bottom-center {
        transform: translateX(-50%);
    }

    .p-toast-center {
        min-width: 20vw;
        transform: translate(-50%, -50%);
    }

    .p-toast-message-enter-active {
        animation: p-animate-toast-enter 300ms ease-out;
    }

    .p-toast-message-leave-active {
        animation: p-animate-toast-leave 250ms ease-in;
    }

    .p-toast-message-leave-to .p-toast-message-content {
        padding-top: 0;
        padding-bottom: 0;
    }

    @keyframes p-animate-toast-enter {
        from {
            opacity: 0;
            transform: scale(0.6);
        }
        to {
            opacity: 1;
            grid-template-rows: 1fr;
        }
    }

     @keyframes p-animate-toast-leave {
        from {
            opacity: 1;
        }
        to {
            opacity: 0;
            margin-bottom: 0;
            grid-template-rows: 0fr;
            transform: translateY(-100%) scale(0.6);
        }
    }
`;var it=(t,i)=>({$implicit:t,closeFn:i}),st=t=>({$implicit:t});function at(t,i){t&1&&q(0)}function rt(t,i){if(t&1&&O(0,at,1,0,"ng-container",3),t&2){let e=l();r("ngTemplateOutlet",e.headlessTemplate)("ngTemplateOutletContext",Se(2,it,e.message,e.onCloseIconClick))}}function lt(t,i){if(t&1&&g(0,"span",4),t&2){let e=l(3);p(e.cn(e.cx("messageIcon"),e.message==null?null:e.message.icon)),r("pBind",e.ptm("messageIcon"))}}function ct(t,i){if(t&1&&(u(),g(0,"svg",11)),t&2){let e=l(4);p(e.cx("messageIcon")),r("pBind",e.ptm("messageIcon")),d("aria-hidden",!0)}}function dt(t,i){if(t&1&&(u(),g(0,"svg",12)),t&2){let e=l(4);p(e.cx("messageIcon")),r("pBind",e.ptm("messageIcon")),d("aria-hidden",!0)}}function pt(t,i){if(t&1&&(u(),g(0,"svg",13)),t&2){let e=l(4);p(e.cx("messageIcon")),r("pBind",e.ptm("messageIcon")),d("aria-hidden",!0)}}function mt(t,i){if(t&1&&(u(),g(0,"svg",14)),t&2){let e=l(4);p(e.cx("messageIcon")),r("pBind",e.ptm("messageIcon")),d("aria-hidden",!0)}}function ut(t,i){if(t&1&&(u(),g(0,"svg",12)),t&2){let e=l(4);p(e.cx("messageIcon")),r("pBind",e.ptm("messageIcon")),d("aria-hidden",!0)}}function ht(t,i){if(t&1&&I(0,ct,1,4,":svg:svg",7)(1,dt,1,4,":svg:svg",8)(2,pt,1,4,":svg:svg",9)(3,mt,1,4,":svg:svg",10)(4,ut,1,4,":svg:svg",8),t&2){let e,o=l(3);k((e=o.message.severity)==="success"?0:e==="info"?1:e==="error"?2:e==="warn"?3:4)}}function gt(t,i){if(t&1&&(ye(0),I(1,lt,1,3,"span",2)(2,ht,5,1),w(3,"div",6)(4,"div",6),te(5),v(),w(6,"div",6),te(7),v()(),Te()),t&2){let e=l(2);c(),k(e.message.icon?1:2),c(2),r("pBind",e.ptm("messageText"))("ngClass",e.cx("messageText")),d("data-p",e.dataP),c(),r("pBind",e.ptm("summary"))("ngClass",e.cx("summary")),d("data-p",e.dataP),c(),Ee(" ",e.message.summary," "),c(),r("pBind",e.ptm("detail"))("ngClass",e.cx("detail")),d("data-p",e.dataP),c(),ke(e.message.detail)}}function ft(t,i){t&1&&q(0)}function bt(t,i){if(t&1&&g(0,"span",4),t&2){let e=l(4);p(e.cn(e.cx("closeIcon"),e.message==null?null:e.message.closeIcon)),r("pBind",e.ptm("closeIcon"))}}function _t(t,i){if(t&1&&O(0,bt,1,3,"span",17),t&2){let e=l(3);r("ngIf",e.message.closeIcon)}}function wt(t,i){if(t&1&&(u(),g(0,"svg",18)),t&2){let e=l(3);p(e.cx("closeIcon")),r("pBind",e.ptm("closeIcon")),d("aria-hidden",!0)}}function vt(t,i){if(t&1){let e=ee();w(0,"div")(1,"button",15),L("click",function(n){y(e);let s=l(2);return T(s.onCloseIconClick(n))})("keydown.enter",function(n){y(e);let s=l(2);return T(s.onCloseIconClick(n))}),I(2,_t,1,1,"span",2)(3,wt,1,4,":svg:svg",16),v()()}if(t&2){let e=l(2);c(),r("pBind",e.ptm("closeButton")),d("class",e.cx("closeButton"))("aria-label",e.closeAriaLabel)("data-p",e.dataP),c(),k(e.message.closeIcon?2:3)}}function Ct(t,i){if(t&1&&(w(0,"div",4),O(1,gt,8,12,"ng-container",5)(2,ft,1,0,"ng-container",3),I(3,vt,4,5,"div"),v()),t&2){let e=l();p(e.cn(e.cx("messageContent"),e.message==null?null:e.message.contentStyleClass)),r("pBind",e.ptm("messageContent")),c(),r("ngIf",!e.template),c(),r("ngTemplateOutlet",e.template)("ngTemplateOutletContext",Me(7,st,e.message)),c(),k((e.message==null?null:e.message.closable)!==!1?3:-1)}}var yt=["message"],Tt=["headless"];function xt(t,i){if(t&1){let e=ee();w(0,"p-toastItem",1),L("onClose",function(n){y(e);let s=l();return T(s.onMessageClose(n))})("onAnimationEnd",function(){y(e);let n=l();return T(n.onAnimationEnd())})("onAnimationStart",function(){y(e);let n=l();return T(n.onAnimationStart())}),v()}if(t&2){let e=i.$implicit,o=i.index,n=l();r("message",e)("index",o)("life",n.life)("clearAll",n.clearAllTrigger())("template",n.template||n._template)("headlessTemplate",n.headlessTemplate||n._headlessTemplate)("pt",n.pt)("unstyled",n.unstyled())("motionOptions",n.computedMotionOptions())}}var It={root:({instance:t})=>{let{_position:i}=t;return{position:"fixed",top:i==="top-right"||i==="top-left"||i==="top-center"?"20px":i==="center"?"50%":null,right:(i==="top-right"||i==="bottom-right")&&"20px",bottom:(i==="bottom-left"||i==="bottom-right"||i==="bottom-center")&&"20px",left:i==="top-left"||i==="bottom-left"?"20px":i==="center"||i==="top-center"||i==="bottom-center"?"50%":null}}},kt={root:({instance:t})=>["p-toast p-component",`p-toast-${t._position}`],message:({instance:t})=>({"p-toast-message":!0,"p-toast-message-info":t.message.severity==="info"||t.message.severity===void 0,"p-toast-message-warn":t.message.severity==="warn","p-toast-message-error":t.message.severity==="error","p-toast-message-success":t.message.severity==="success","p-toast-message-secondary":t.message.severity==="secondary","p-toast-message-contrast":t.message.severity==="contrast"}),messageContent:"p-toast-message-content",messageIcon:({instance:t})=>({"p-toast-message-icon":!0,[`pi ${t.message.icon}`]:!!t.message.icon}),messageText:"p-toast-message-text",summary:"p-toast-summary",detail:"p-toast-detail",closeButton:"p-toast-close-button",closeIcon:({instance:t})=>({"p-toast-close-icon":!0,[`pi ${t.message.closeIcon}`]:!!t.message.closeIcon})},U=(()=>{class t extends He{name="toast";style=Xe;classes=kt;inlineStyles=It;static \u0275fac=(()=>{let e;return function(n){return(e||(e=x(t)))(n||t)}})();static \u0275prov=f({token:t,factory:t.\u0275fac})}return t})();var Ke=new N("TOAST_INSTANCE"),Et=(()=>{class t extends re{zone;message;index;life;template;headlessTemplate;showTransformOptions;hideTransformOptions;showTransitionOptions;hideTransitionOptions;motionOptions=F();clearAll=F(null);onAnimationStart=oe();onAnimationEnd=oe();onBeforeEnter(e){this.onAnimationStart.emit(e.element)}onAfterLeave(e){!this.visible()&&!this.isDestroyed&&(this.onClose.emit({index:this.index,message:this.message}),this.isDestroyed||this.onAnimationEnd.emit(e.element))}onClose=new Y;_componentStyle=m(U);timeout;visible=X(void 0);isDestroyed=!1;isClosing=!1;constructor(e){super(),this.zone=e,we(()=>{this.clearAll()&&this.visible.set(!1)})}onAfterViewInit(){this.message?.sticky&&this.visible.set(!0),this.initTimeout()}initTimeout(){this.message?.sticky||(this.clearTimeout(),this.zone.runOutsideAngular(()=>{this.visible.set(!0),this.timeout=setTimeout(()=>{this.visible.set(!1)},this.message?.life||this.life||3e3)}))}clearTimeout(){this.timeout&&(clearTimeout(this.timeout),this.timeout=null)}onMouseEnter(){this.clearTimeout()}onMouseLeave(){this.isClosing||this.initTimeout()}onCloseIconClick=e=>{this.isClosing=!0,this.clearTimeout(),this.visible.set(!1),e.preventDefault()};get closeAriaLabel(){return this.config.translation.aria?this.config.translation.aria.close:void 0}onDestroy(){this.isDestroyed=!0,this.clearTimeout(),this.visible.set(!1)}get dataP(){return this.cn({[this.message?.severity]:this.message?.severity})}static \u0275fac=function(o){return new(o||t)(ve(_e))};static \u0275cmp=b({type:t,selectors:[["p-toastItem"]],inputs:{message:"message",index:[2,"index","index",D],life:[2,"life","life",D],template:"template",headlessTemplate:"headlessTemplate",showTransformOptions:"showTransformOptions",hideTransformOptions:"hideTransformOptions",showTransitionOptions:"showTransitionOptions",hideTransitionOptions:"hideTransitionOptions",motionOptions:[1,"motionOptions"],clearAll:[1,"clearAll"]},outputs:{onAnimationStart:"onAnimationStart",onAnimationEnd:"onAnimationEnd",onClose:"onClose"},features:[ne([U]),_],decls:4,vars:10,consts:[["container",""],["role","alert","aria-live","assertive","aria-atomic","true",3,"pMotionOnBeforeEnter","pMotionOnAfterLeave","mouseenter","mouseleave","pMotion","pMotionAppear","pMotionName","pMotionOptions","pBind"],[3,"pBind","class"],[4,"ngTemplateOutlet","ngTemplateOutletContext"],[3,"pBind"],[4,"ngIf"],[3,"pBind","ngClass"],["data-p-icon","check",3,"pBind","class"],["data-p-icon","info-circle",3,"pBind","class"],["data-p-icon","times-circle",3,"pBind","class"],["data-p-icon","exclamation-triangle",3,"pBind","class"],["data-p-icon","check",3,"pBind"],["data-p-icon","info-circle",3,"pBind"],["data-p-icon","times-circle",3,"pBind"],["data-p-icon","exclamation-triangle",3,"pBind"],["type","button","autofocus","",3,"click","keydown.enter","pBind"],["data-p-icon","times",3,"pBind","class"],[3,"pBind","class",4,"ngIf"],["data-p-icon","times",3,"pBind"]],template:function(o,n){o&1&&(w(0,"div",1,0),L("pMotionOnBeforeEnter",function(a){return n.onBeforeEnter(a)})("pMotionOnAfterLeave",function(a){return n.onAfterLeave(a)})("mouseenter",function(){return n.onMouseEnter()})("mouseleave",function(){return n.onMouseLeave()}),I(2,rt,1,5,"ng-container")(3,Ct,4,9,"div",2),v()),o&2&&(p(n.cn(n.cx("message"),n.message==null?null:n.message.styleClass)),r("pMotion",n.visible())("pMotionAppear",!0)("pMotionName","p-toast-message")("pMotionOptions",n.motionOptions())("pBind",n.ptm("message")),d("id",n.message==null?null:n.message.id)("data-p",n.dataP),c(2),k(n.headlessTemplate?2:3))},dependencies:[ie,Oe,Be,Ne,$e,Qe,Ye,Ze,ze,ae,B,Ge,Ue],encapsulation:2,changeDetection:0})}return t})(),bn=(()=>{class t extends re{componentName="Toast";$pcToast=m(Ke,{optional:!0,skipSelf:!0})??void 0;bindDirectiveInstance=m(B,{self:!0});onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptms(["host","root"]))}key;autoZIndex=!0;baseZIndex=0;life=3e3;styleClass;get position(){return this._position}set position(e){this._position=e,this.cd.markForCheck()}preventOpenDuplicates=!1;preventDuplicates=!1;showTransformOptions="translateY(100%)";hideTransformOptions="translateY(-100%)";showTransitionOptions="300ms ease-out";hideTransitionOptions="250ms ease-in";motionOptions=F(void 0);computedMotionOptions=Ae(()=>G(G({},this.ptm("motion")),this.motionOptions()));breakpoints;onClose=new Y;template;headlessTemplate;messageSubscription;clearSubscription;messages;messagesArchieve;_position="top-right";messageService=m(Ve);_componentStyle=m(U);styleElement;id=A("pn_id_");templates;clearAllTrigger=X(null);constructor(){super()}onInit(){this.messageSubscription=this.messageService.messageObserver.subscribe(e=>{if(e)if(Array.isArray(e)){let o=e.filter(n=>this.canAdd(n));this.add(o)}else this.canAdd(e)&&this.add([e])}),this.clearSubscription=this.messageService.clearObserver.subscribe(e=>{e?this.key===e&&this.clearAll():this.clearAll(),this.cd.markForCheck()})}clearAll(){this.clearAllTrigger.set({})}_template;_headlessTemplate;onAfterContentInit(){this.templates?.forEach(e=>{switch(e.getType()){case"message":this._template=e.template;break;case"headless":this._headlessTemplate=e.template;break;default:this._template=e.template;break}})}onAfterViewInit(){this.breakpoints&&this.createStyle()}add(e){this.messages=this.messages?[...this.messages,...e]:[...e],this.preventDuplicates&&(this.messagesArchieve=this.messagesArchieve?[...this.messagesArchieve,...e]:[...e]),this.cd.markForCheck()}canAdd(e){let o=this.key===e.key;return o&&this.preventOpenDuplicates&&(o=!this.containsMessage(this.messages,e)),o&&this.preventDuplicates&&(o=!this.containsMessage(this.messagesArchieve,e)),o}containsMessage(e,o){return e?e.find(n=>n.summary===o.summary&&n.detail==o.detail&&n.severity===o.severity)!=null:!1}onMessageClose(e){this.messages?.splice(e.index,1),this.onClose.emit({message:e.message}),this.onAnimationEnd(),this.cd.detectChanges()}onAnimationStart(){this.renderer.setAttribute(this.el?.nativeElement,this.id,""),this.autoZIndex&&this.el?.nativeElement.style.zIndex===""&&$.set("modal",this.el?.nativeElement,this.baseZIndex||this.config.zIndex.modal)}onAnimationEnd(){this.autoZIndex&&Re(this.messages)&&$.clear(this.el?.nativeElement)}createStyle(){if(!this.styleElement){this.styleElement=this.renderer.createElement("style"),this.styleElement.type="text/css",se(this.styleElement,"nonce",this.config?.csp()?.nonce),this.renderer.appendChild(this.document.head,this.styleElement);let e="";for(let o in this.breakpoints){let n="";for(let s in this.breakpoints[o])n+=s+":"+this.breakpoints[o][s]+" !important;";e+=`
                    @media screen and (max-width: ${o}) {
                        .p-toast[${this.id}] {
                           ${n}
                        }
                    }
                `}this.renderer.setProperty(this.styleElement,"innerHTML",e),se(this.styleElement,"nonce",this.config?.csp()?.nonce)}}destroyStyle(){this.styleElement&&(this.renderer.removeChild(this.document.head,this.styleElement),this.styleElement=null)}onDestroy(){this.messageSubscription&&this.messageSubscription.unsubscribe(),this.el&&this.autoZIndex&&$.clear(this.el.nativeElement),this.clearSubscription&&this.clearSubscription.unsubscribe(),this.destroyStyle()}get dataP(){return this.cn({[this.position]:this.position})}static \u0275fac=function(o){return new(o||t)};static \u0275cmp=b({type:t,selectors:[["p-toast"]],contentQueries:function(o,n,s){if(o&1&&xe(s,yt,5)(s,Tt,5)(s,Fe,4),o&2){let a;R(a=V())&&(n.template=a.first),R(a=V())&&(n.headlessTemplate=a.first),R(a=V())&&(n.templates=a)}},hostVars:5,hostBindings:function(o,n){o&2&&(d("data-p",n.dataP),Ie(n.sx("root")),p(n.cn(n.cx("root"),n.styleClass)))},inputs:{key:"key",autoZIndex:[2,"autoZIndex","autoZIndex",H],baseZIndex:[2,"baseZIndex","baseZIndex",D],life:[2,"life","life",D],styleClass:"styleClass",position:"position",preventOpenDuplicates:[2,"preventOpenDuplicates","preventOpenDuplicates",H],preventDuplicates:[2,"preventDuplicates","preventDuplicates",H],showTransformOptions:"showTransformOptions",hideTransformOptions:"hideTransformOptions",showTransitionOptions:"showTransitionOptions",hideTransitionOptions:"hideTransitionOptions",motionOptions:[1,"motionOptions"],breakpoints:"breakpoints"},outputs:{onClose:"onClose"},features:[ne([U,{provide:Ke,useExisting:t},{provide:Pe,useExisting:t}]),Ce([B]),_],decls:1,vars:1,consts:[[3,"message","index","life","clearAll","template","headlessTemplate","pt","unstyled","motionOptions","onClose","onAnimationEnd","onAnimationStart",4,"ngFor","ngForOf"],[3,"onClose","onAnimationEnd","onAnimationStart","message","index","life","clearAll","template","headlessTemplate","pt","unstyled","motionOptions"]],template:function(o,n){o&1&&O(0,xt,1,9,"p-toastItem",0),o&2&&r("ngForOf",n.messages)},dependencies:[ie,De,Et,ae],encapsulation:2,changeDetection:0})}return t})();var qe=class t{constructor(){this.http=m(Le);this.jwtHelper=m(z);this.appConfig=m(Je);this.log=m(We);this._token=null;this.loggedIn$=new ce(!1);this.ttl=0;this.renewAfter=0;this.logTimestamp=0;this.ensureLoggedIn$=null;this.tokenRenewal=!0,this.isRenewing=!1;let i=sessionStorage.getItem("token");i&&!this.jwtHelper.isTokenExpired(i)&&(this._token=i,this.currentUser=this.jwtHelper.decodeToken(i),this.loggedIn$.next(!0))}getTimestamp(){return Math.round(new Date().getTime()/1e3)}login(i){this.log.log("authService.login() entering"),this.logTimestamp=this.getTimestamp();let e={username:i.username,password:i.password},o="/api/";return this.log.log("login",o+"authenticate/user",{username:e.username}),this.http.post(o+"authenticate/user",JSON.stringify(e)).pipe(W(n=>{let s=n,a="";if(i.username===""&&(a="anonymous "),s&&s.token){this._token=s.token,sessionStorage.setItem("token",this._token),this.currentUser=this.jwtHelper.decodeToken(this._token);let h=this.currentUser;return this.ttl=Math.round((h.exp-h.iat)/60/60*100)/100,this.renewAfter=h.iat+this.ttl*60*60/2,this.tokenRenewal=!0,this.log.log(a+"login:","success"),this.expiredLogin=!1,this.loggedIn$.next(!0),!0}else return this.log.log(a+"login:","fail"),!1}),ue(n=>n.status===401?(this.log.log("login:","rejected"),J(!1)):pe(()=>n)))}ensureLoggedIn(){return this.isLoggedIn()?J(!0):(this.ensureLoggedIn$||(this.ensureLoggedIn$=this.login({username:"",password:""}).pipe(fe(1))),this.ensureLoggedIn$)}logout(){this._token=null,sessionStorage.removeItem("token"),this.currentUser=null,this.ensureLoggedIn$=null,this.loggedIn$.next(!1)}endWebifSession(){this.http.delete("/api/authenticate/session").subscribe({error:i=>this.log.warn("endWebifSession: failed, status",i.status)})}loginRequired(){return this.appConfig.snapshot.loginRequired!==!1}getNewToken(){let i="/api/";return this.log.log("getNewToken",i+"authenticate/renew"),this.http.put(i+"authenticate/renew","").pipe(W(e=>e.token))}renewToken(){if(this.log.warn("authService.renewToken()"),this.isRenewing){this.log.warn("renewToken: Already renewing");return}this.logTimestamp=this.getTimestamp();let i=this._token??"",e=i;this.isRenewing=!0,this.getNewToken().pipe(he(1),ge(()=>this.isRenewing=!1)).subscribe({next:o=>{e=o;let n=this.jwtHelper.decodeToken(e);i===e?(this.log.warn("- Token renewal is disabled"),this.tokenRenewal=!1):(this._token=e,sessionStorage.setItem("token",e),this.ttl=Math.round((n.exp-n.iat)/60/60*100)/100,this.renewAfter=n.iat+this.ttl*60*60/2)},error:o=>this.log.warn("renewToken: Renewal failed, status",o.status)})}isLoggedIn(){this.log.log("AuthService.isLoggedIn() entered");let i=this._token;if(i===null)return this.log.log("AuthService.isLoggedIn() no token --> leaving"),!1;let e=this.jwtHelper.decodeToken(i),o=this.getTimestamp();this.ttl===0&&(this.ttl=Math.round((e.exp-e.iat)/60/60*100)/100,this.renewAfter=e.iat+this.ttl*60*60/2),this.renewAfter===0&&(this.renewAfter=e.iat+this.ttl*60*60/2);let n=!this.jwtHelper.isTokenExpired(i);return n&&this.logTimestamp<o&&(this.log.log("Login expires in "+Math.round((e.exp-o)/6)/10+" Min"),this.tokenRenewal&&this.log.log("Login renew in "+Math.round((this.renewAfter-o)/6)/10+" Min"),this.logTimestamp=o+60),e.exp!==null?(this.expiredLogin?this.log.warn("Token already expired"):(this.expiredLogin=this.jwtHelper.isTokenExpired(i),this.expiredLogin&&this.log.warn("Token expired",{decodedToken:e})),this.tokenRenewal&&n&&this.renewAfter<o&&this.renewToken(),this.log.log("AuthService.isLoggedIn() return ",{loggedIn:n}),n):!1}getToken(){return this._token}isSecuredByLogin(){return!0}static{this.\u0275fac=function(e){return new(e||t)}}static{this.\u0275prov=f({token:t,factory:t.\u0275fac,providedIn:"root"})}};export{le as a,Vt as b,bn as c,qe as d};
