import{a as Mt,b as kt}from"./chunk-S62J4QMY.js";import{F as Nt,G as Ct,H as It,q as yt,s as Tt}from"./chunk-5YCS56XQ.js";import{$ as _t,Aa as wt,Ia as Dt,Ja as at,L as et,Ma as k,Oa as E,Pa as F,Qa as c,Ra as A,Y as nt,bb as ot,cb as Et,ga as xt,ha as Bt,ia as V,n as G,oa as it,r as R,ra as z,v as J}from"./chunk-6HHE42SN.js";import{$ as o,$b as f,$c as mt,Ab as D,Bb as N,Gb as p,Hb as P,Hc as vt,Ib as $,Jb as U,Mc as ht,Nc as l,Pb as q,Qb as tt,Rb as ct,Rc as b,Ub as O,Uc as gt,V as L,Vc as W,W as T,Wb as g,Xa as h,Xb as C,Yb as I,Z as _,Zb as dt,_b as ut,_c as y,ac as v,bc as bt,dc as pt,ec as ft,fa as X,ga as Y,ha as Z,ic as d,jb as x,lb as lt,nb as B,ob as w,pb as S,qa as K,ta as Q,uc as M,v as st,va as u,xa as rt,xb as m}from"./chunk-IEXD444E.js";var Ft=`
    .p-tabs {
        display: flex;
        flex-direction: column;
    }

    .p-tablist {
        display: flex;
        position: relative;
        overflow: hidden;
        background: dt('tabs.tablist.background');
    }

    .p-tablist-viewport {
        overflow-x: auto;
        overflow-y: hidden;
        scroll-behavior: smooth;
        scrollbar-width: none;
        overscroll-behavior: contain auto;
    }

    .p-tablist-viewport::-webkit-scrollbar {
        display: none;
    }

    .p-tablist-tab-list {
        position: relative;
        display: flex;
        border-style: solid;
        border-color: dt('tabs.tablist.border.color');
        border-width: dt('tabs.tablist.border.width');
    }

    .p-tablist-content {
        flex-grow: 1;
    }

    .p-tablist-nav-button {
        all: unset;
        position: absolute !important;
        flex-shrink: 0;
        inset-block-start: 0;
        z-index: 2;
        height: 100%;
        display: flex;
        align-items: center;
        justify-content: center;
        background: dt('tabs.nav.button.background');
        color: dt('tabs.nav.button.color');
        width: dt('tabs.nav.button.width');
        transition:
            color dt('tabs.transition.duration'),
            outline-color dt('tabs.transition.duration'),
            box-shadow dt('tabs.transition.duration');
        box-shadow: dt('tabs.nav.button.shadow');
        outline-color: transparent;
        cursor: pointer;
    }

    .p-tablist-nav-button:focus-visible {
        z-index: 1;
        box-shadow: dt('tabs.nav.button.focus.ring.shadow');
        outline: dt('tabs.nav.button.focus.ring.width') dt('tabs.nav.button.focus.ring.style') dt('tabs.nav.button.focus.ring.color');
        outline-offset: dt('tabs.nav.button.focus.ring.offset');
    }

    .p-tablist-nav-button:hover {
        color: dt('tabs.nav.button.hover.color');
    }

    .p-tablist-prev-button {
        inset-inline-start: 0;
    }

    .p-tablist-next-button {
        inset-inline-end: 0;
    }

    .p-tablist-prev-button:dir(rtl),
    .p-tablist-next-button:dir(rtl) {
        transform: rotate(180deg);
    }

    .p-tab {
        flex-shrink: 0;
        cursor: pointer;
        user-select: none;
        position: relative;
        border-style: solid;
        white-space: nowrap;
        gap: dt('tabs.tab.gap');
        background: dt('tabs.tab.background');
        border-width: dt('tabs.tab.border.width');
        border-color: dt('tabs.tab.border.color');
        color: dt('tabs.tab.color');
        padding: dt('tabs.tab.padding');
        font-weight: dt('tabs.tab.font.weight');
        transition:
            background dt('tabs.transition.duration'),
            border-color dt('tabs.transition.duration'),
            color dt('tabs.transition.duration'),
            outline-color dt('tabs.transition.duration'),
            box-shadow dt('tabs.transition.duration');
        margin: dt('tabs.tab.margin');
        outline-color: transparent;
    }

    .p-tab:not(.p-disabled):focus-visible {
        z-index: 1;
        box-shadow: dt('tabs.tab.focus.ring.shadow');
        outline: dt('tabs.tab.focus.ring.width') dt('tabs.tab.focus.ring.style') dt('tabs.tab.focus.ring.color');
        outline-offset: dt('tabs.tab.focus.ring.offset');
    }

    .p-tab:not(.p-tab-active):not(.p-disabled):hover {
        background: dt('tabs.tab.hover.background');
        border-color: dt('tabs.tab.hover.border.color');
        color: dt('tabs.tab.hover.color');
    }

    .p-tab-active {
        background: dt('tabs.tab.active.background');
        border-color: dt('tabs.tab.active.border.color');
        color: dt('tabs.tab.active.color');
    }

    .p-tabpanels {
        background: dt('tabs.tabpanel.background');
        color: dt('tabs.tabpanel.color');
        padding: dt('tabs.tabpanel.padding');
        outline: 0 none;
    }

    .p-tabpanel:focus-visible {
        box-shadow: dt('tabs.tabpanel.focus.ring.shadow');
        outline: dt('tabs.tabpanel.focus.ring.width') dt('tabs.tabpanel.focus.ring.style') dt('tabs.tabpanel.focus.ring.color');
        outline-offset: dt('tabs.tabpanel.focus.ring.offset');
    }

    .p-tablist-active-bar {
        z-index: 1;
        display: block;
        position: absolute;
        inset-block-end: dt('tabs.active.bar.bottom');
        height: dt('tabs.active.bar.height');
        background: dt('tabs.active.bar.background');
        transition: 250ms cubic-bezier(0.35, 0, 0.25, 1);
    }
`;var j=["*"],qt=["previcon"],Wt=["nexticon"],Kt=["content"],Gt=["prevButton"],Jt=["nextButton"],Xt=["inkbar"],Yt=["tabs"];function Zt(e,s){e&1&&q(0)}function te(e,s){if(e&1&&S(0,Zt,1,0,"ng-container",11),e&2){let t=g(2);p("ngTemplateOutlet",t.prevIconTemplate||t._prevIconTemplate)}}function ee(e,s){e&1&&(Z(),U(0,"svg",10))}function ne(e,s){if(e&1){let t=tt();P(0,"button",9,3),O("click",function(){X(t);let n=g();return Y(n.onPrevButtonClick())}),D(2,te,1,1,"ng-container")(3,ee,1,0,":svg:svg",10),$()}if(e&2){let t=g();d(t.cx("prevButton")),p("pBind",t.ptm("prevButton")),m("aria-label",t.prevButtonAriaLabel)("tabindex",t.tabindex())("data-pc-group-section","navigator"),h(2),N(t.prevIconTemplate||t._prevIconTemplate?2:3)}}function ie(e,s){e&1&&q(0)}function ae(e,s){if(e&1&&S(0,ie,1,0,"ng-container",11),e&2){let t=g(2);p("ngTemplateOutlet",t.nextIconTemplate||t._nextIconTemplate)}}function oe(e,s){e&1&&(Z(),U(0,"svg",12))}function se(e,s){if(e&1){let t=tt();P(0,"button",9,4),O("click",function(){X(t);let n=g();return Y(n.onNextButtonClick())}),D(2,ae,1,1,"ng-container")(3,oe,1,0,":svg:svg",12),$()}if(e&2){let t=g();d(t.cx("nextButton")),p("pBind",t.ptm("nextButton")),m("aria-label",t.nextButtonAriaLabel)("tabindex",t.tabindex())("data-pc-group-section","navigator"),h(2),N(t.nextIconTemplate||t._nextIconTemplate?2:3)}}function re(e,s){e&1&&I(0)}function le(e,s){e&1&&q(0)}function ce(e,s){if(e&1&&S(0,le,1,0,"ng-container",1),e&2){let t=g(),i=ft(1);p("ngTemplateOutlet",t.content()?t.content():i)}}var de={root:({instance:e})=>["p-tabs p-component",{"p-tabs-scrollable":e.scrollable()}]},At=(()=>{class e extends k{name="tabs";style=Ft;classes=de;static \u0275fac=(()=>{let t;return function(n){return(t||(t=u(e)))(n||e)}})();static \u0275prov=T({token:e,factory:e.\u0275fac})}return e})();var Lt=new _("TABS_INSTANCE"),H=(()=>{class e extends F{componentName="Tabs";$pcTabs=o(Lt,{optional:!0,skipSelf:!0})??void 0;bindDirectiveInstance=o(c,{self:!0});onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptms(["host","root"]))}value=W(void 0);scrollable=b(!1,{transform:y});lazy=b(!1,{transform:y});selectOnFocus=b(!1,{transform:y});showNavigators=b(!0,{transform:y});tabindex=b(0,{transform:mt});id=K(wt("pn_id_"));_componentStyle=o(At);updateValue(t){this.value.update(()=>t)}static \u0275fac=(()=>{let t;return function(n){return(t||(t=u(e)))(n||e)}})();static \u0275cmp=x({type:e,selectors:[["p-tabs"]],hostVars:3,hostBindings:function(i,n){i&2&&(m("id",n.id()),d(n.cx("root")))},inputs:{value:[1,"value"],scrollable:[1,"scrollable"],lazy:[1,"lazy"],selectOnFocus:[1,"selectOnFocus"],showNavigators:[1,"showNavigators"],tabindex:[1,"tabindex"]},outputs:{value:"valueChange"},features:[M([At,{provide:Lt,useExisting:e},{provide:E,useExisting:e}]),B([c]),w],ngContentSelectors:j,decls:1,vars:0,template:function(i,n){i&1&&(C(),I(0))},dependencies:[R,A],encapsulation:2,changeDetection:0})}return e})(),ue={root:({instance:e})=>["p-tab",{"p-tab-active":e.active(),"p-disabled":e.disabled()}]},St=(()=>{class e extends k{name="tab";classes=ue;static \u0275fac=(()=>{let t;return function(n){return(t||(t=u(e)))(n||e)}})();static \u0275prov=T({token:e,factory:e.\u0275fac})}return e})();var be={root:"p-tablist",content:"p-tablist-content p-tablist-viewport",tabList:"p-tablist-tab-list",activeBar:"p-tablist-active-bar",prevButton:"p-tablist-prev-button p-tablist-nav-button",nextButton:"p-tablist-next-button p-tablist-nav-button"},Pt=(()=>{class e extends k{name="tablist";classes=be;static \u0275fac=(()=>{let t;return function(n){return(t||(t=u(e)))(n||e)}})();static \u0275prov=T({token:e,factory:e.\u0275fac})}return e})();var Ot=new _("TABLIST_INSTANCE"),pe=(()=>{class e extends F{componentName="TabList";$pcTabList=o(Ot,{optional:!0,skipSelf:!0})??void 0;bindDirectiveInstance=o(c,{self:!0});onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptms(["host","root"]))}prevIconTemplate;nextIconTemplate;templates;content;prevButton;nextButton;inkbar;tabs;pcTabs=o(L(()=>H));isPrevButtonEnabled=K(!1);isNextButtonEnabled=K(!1);resizeObserver;showNavigators=l(()=>this.pcTabs.showNavigators());tabindex=l(()=>this.pcTabs.tabindex());scrollable=l(()=>this.pcTabs.scrollable());_componentStyle=o(Pt);constructor(){super(),Q(()=>{this.pcTabs.value(),J(this.platformId)&&setTimeout(()=>{this.updateInkBar()})})}get prevButtonAriaLabel(){return this.config?.translation?.aria?.previous}get nextButtonAriaLabel(){return this.config?.translation?.aria?.next}onAfterViewInit(){this.showNavigators()&&J(this.platformId)&&(this.updateButtonState(),this.bindResizeObserver())}_prevIconTemplate;_nextIconTemplate;onAfterContentInit(){this.templates?.forEach(t=>{switch(t.getType()){case"previcon":this._prevIconTemplate=t.template;break;case"nexticon":this._nextIconTemplate=t.template;break}})}onDestroy(){this.unbindResizeObserver()}onScroll(t){this.showNavigators()&&this.updateButtonState(),t.preventDefault()}onPrevButtonClick(){let t=this.content.nativeElement,i=z(t),n=Math.abs(t.scrollLeft)-i,a=n<=0?0:n;t.scrollLeft=nt(t)?-1*a:a}onNextButtonClick(){let t=this.content.nativeElement,i=z(t)-this.getVisibleButtonWidths(),n=t.scrollLeft+i,a=t.scrollWidth-i,r=n>=a?a:n;t.scrollLeft=nt(t)?-1*r:r}updateButtonState(){let t=this.content?.nativeElement,i=this.el?.nativeElement,{scrollWidth:n,offsetWidth:a}=t,r=Math.abs(t.scrollLeft),$t=z(t);this.isPrevButtonEnabled.set(r!==0),this.isNextButtonEnabled.set(i.offsetWidth>=a&&Math.abs(r-n+$t)>1)}updateInkBar(){let t=this.content?.nativeElement,i=this.inkbar?.nativeElement,n=this.tabs?.nativeElement,a=xt(t,'[data-pc-name="tab"][data-p-active="true"]');i&&(i.style.width=_t(a)+"px",i.style.left=it(a).left-it(n).left+"px")}getVisibleButtonWidths(){let t=this.prevButton?.nativeElement,i=this.nextButton?.nativeElement;return[t,i].reduce((n,a)=>a?n+z(a):n,0)}bindResizeObserver(){this.resizeObserver=new ResizeObserver(()=>this.updateButtonState()),this.resizeObserver.observe(this.el.nativeElement)}unbindResizeObserver(){this.resizeObserver&&(this.resizeObserver.unobserve(this.el.nativeElement),this.resizeObserver=null)}static \u0275fac=function(i){return new(i||e)};static \u0275cmp=x({type:e,selectors:[["p-tablist"]],contentQueries:function(i,n,a){if(i&1&&dt(a,qt,4)(a,Wt,4)(a,Dt,4),i&2){let r;f(r=v())&&(n.prevIconTemplate=r.first),f(r=v())&&(n.nextIconTemplate=r.first),f(r=v())&&(n.templates=r)}},viewQuery:function(i,n){if(i&1&&ut(Kt,5)(Gt,5)(Jt,5)(Xt,5)(Yt,5),i&2){let a;f(a=v())&&(n.content=a.first),f(a=v())&&(n.prevButton=a.first),f(a=v())&&(n.nextButton=a.first),f(a=v())&&(n.inkbar=a.first),f(a=v())&&(n.tabs=a.first)}},hostVars:2,hostBindings:function(i,n){i&2&&d(n.cx("root"))},features:[M([Pt,{provide:Ot,useExisting:e},{provide:E,useExisting:e}]),B([c]),w],ngContentSelectors:j,decls:9,vars:11,consts:[["content",""],["tabs",""],["inkbar",""],["prevButton",""],["nextButton",""],["type","button","pRipple","",3,"pBind","class"],[3,"scroll","pBind"],["role","tablist",3,"pBind"],["role","presentation",3,"pBind"],["type","button","pRipple","",3,"click","pBind"],["data-p-icon","chevron-left"],[4,"ngTemplateOutlet"],["data-p-icon","chevron-right"]],template:function(i,n){i&1&&(C(),D(0,ne,4,7,"button",5),P(1,"div",6,0),O("scroll",function(r){return n.onScroll(r)}),P(3,"div",7,1),I(5),U(6,"span",8,2),$()(),D(8,se,4,7,"button",5)),i&2&&(N(n.showNavigators()&&n.isPrevButtonEnabled()?0:-1),h(),d(n.cx("content")),p("pBind",n.ptm("content")),h(2),d(n.cx("tabList")),p("pBind",n.ptm("tabList")),h(3),d(n.cx("activeBar")),p("pBind",n.ptm("activeBar")),h(2),N(n.showNavigators()&&n.isNextButtonEnabled()?8:-1))},dependencies:[R,G,Mt,kt,Et,ot,at,A,c],encapsulation:2,changeDetection:0})}return e})(),Rt=new _("TAB_INSTANCE"),He=(()=>{class e extends F{componentName="Tab";$pcTab=o(Rt,{optional:!0,skipSelf:!0})??void 0;bindDirectiveInstance=o(c,{self:!0});onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptms(["host","root"]))}value=W();disabled=b(!1,{transform:y});pcTabs=o(L(()=>H));pcTabList=o(L(()=>pe));el=o(rt);_componentStyle=o(St);ripple=l(()=>this.config.ripple());id=l(()=>`${this.pcTabs.id()}_tab_${this.value()}`);ariaControls=l(()=>`${this.pcTabs.id()}_tabpanel_${this.value()}`);active=l(()=>et(this.pcTabs.value(),this.value()));tabindex=l(()=>this.disabled()?-1:this.active()?this.pcTabs.tabindex():-1);mutationObserver;onFocus(t){this.disabled()||this.pcTabs.selectOnFocus()&&this.changeActiveValue()}onClick(t){this.disabled()||this.changeActiveValue()}onKeyDown(t){switch(t.code){case"ArrowRight":this.onArrowRightKey(t);break;case"ArrowLeft":this.onArrowLeftKey(t);break;case"Home":this.onHomeKey(t);break;case"End":this.onEndKey(t);break;case"PageDown":this.onPageDownKey(t);break;case"PageUp":this.onPageUpKey(t);break;case"Enter":case"NumpadEnter":case"Space":this.onEnterKey(t);break;default:break}t.stopPropagation()}onAfterViewInit(){this.bindMutationObserver()}onArrowRightKey(t){let i=this.findNextTab(t.currentTarget);i?this.changeFocusedTab(t,i):this.onHomeKey(t),t.preventDefault()}onArrowLeftKey(t){let i=this.findPrevTab(t.currentTarget);i?this.changeFocusedTab(t,i):this.onEndKey(t),t.preventDefault()}onHomeKey(t){let i=this.findFirstTab();this.changeFocusedTab(t,i),t.preventDefault()}onEndKey(t){let i=this.findLastTab();this.changeFocusedTab(t,i),t.preventDefault()}onPageDownKey(t){this.scrollInView(this.findLastTab()),t.preventDefault()}onPageUpKey(t){this.scrollInView(this.findFirstTab()),t.preventDefault()}onEnterKey(t){this.disabled()||this.changeActiveValue(),t.preventDefault()}findNextTab(t,i=!1){let n=i?t:t.nextElementSibling;return n?V(n,"data-p-disabled")||V(n,"data-pc-section")==="activebar"?this.findNextTab(n):n:null}findPrevTab(t,i=!1){let n=i?t:t.previousElementSibling;return n?V(n,"data-p-disabled")||V(n,"data-pc-section")==="activebar"?this.findPrevTab(n):n:null}findFirstTab(){return this.findNextTab(this.pcTabList?.tabs?.nativeElement?.firstElementChild,!0)}findLastTab(){return this.findPrevTab(this.pcTabList?.tabs?.nativeElement?.lastElementChild,!0)}changeActiveValue(){this.pcTabs.updateValue(this.value())}changeFocusedTab(t,i){Bt(i),this.scrollInView(i)}scrollInView(t){t?.scrollIntoView?.({block:"nearest"})}bindMutationObserver(){J(this.platformId)&&(this.mutationObserver=new MutationObserver(t=>{t.forEach(()=>{this.active()&&this.pcTabList?.updateInkBar()})}),this.mutationObserver.observe(this.el.nativeElement,{childList:!0,characterData:!0,subtree:!0}))}unbindMutationObserver(){this.mutationObserver?.disconnect()}onDestroy(){this.mutationObserver&&this.unbindMutationObserver()}static \u0275fac=(()=>{let t;return function(n){return(t||(t=u(e)))(n||e)}})();static \u0275cmp=x({type:e,selectors:[["p-tab"]],hostVars:10,hostBindings:function(i,n){i&1&&O("focus",function(r){return n.onFocus(r)})("click",function(r){return n.onClick(r)})("keydown",function(r){return n.onKeyDown(r)}),i&2&&(m("id",n.id())("aria-controls",n.ariaControls())("role","tab")("aria-selected",n.active())("aria-disabled",n.disabled())("data-p-disabled",n.disabled())("data-p-active",n.active())("tabindex",n.tabindex()),d(n.cx("root")))},inputs:{value:[1,"value"],disabled:[1,"disabled"]},outputs:{value:"valueChange"},features:[M([St,{provide:Rt,useExisting:e},{provide:E,useExisting:e}]),B([ot,c]),w],ngContentSelectors:j,decls:1,vars:0,template:function(i,n){i&1&&(C(),I(0))},dependencies:[R,at,A],encapsulation:2,changeDetection:0})}return e})(),fe={root:({instance:e})=>["p-tabpanel",{"p-tabpanel-active":e.active()}]},Vt=(()=>{class e extends k{name="tabpanel";classes=fe;static \u0275fac=(()=>{let t;return function(n){return(t||(t=u(e)))(n||e)}})();static \u0275prov=T({token:e,factory:e.\u0275fac})}return e})();var zt=new _("TABPANEL_INSTANCE"),Ke=(()=>{class e extends F{componentName="TabPanel";$pcTabPanel=o(zt,{optional:!0,skipSelf:!0})??void 0;bindDirectiveInstance=o(c,{self:!0});pcTabs=o(L(()=>H));onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptms(["host","root"]))}lazy=b(!1,{transform:y});value=W(void 0);content=gt("content");id=l(()=>`${this.pcTabs.id()}_tabpanel_${this.value()}`);ariaLabelledby=l(()=>`${this.pcTabs.id()}_tab_${this.value()}`);active=l(()=>et(this.pcTabs.value(),this.value()));isLazyEnabled=l(()=>this.pcTabs.lazy()||this.lazy());hasBeenRendered=!1;shouldRender=l(()=>!this.isLazyEnabled()||this.hasBeenRendered?!0:this.active()?(this.hasBeenRendered=!0,!0):!1);_componentStyle=o(Vt);static \u0275fac=(()=>{let t;return function(n){return(t||(t=u(e)))(n||e)}})();static \u0275cmp=x({type:e,selectors:[["p-tabpanel"]],contentQueries:function(i,n,a){i&1&&bt(a,n.content,Kt,5),i&2&&pt()},hostVars:7,hostBindings:function(i,n){i&2&&(ct("hidden",!n.active()),m("id",n.id())("role","tabpanel")("aria-labelledby",n.ariaLabelledby())("data-p-active",n.active()),d(n.cx("root")))},inputs:{lazy:[1,"lazy"],value:[1,"value"]},outputs:{value:"valueChange"},features:[M([Vt,{provide:zt,useExisting:e},{provide:E,useExisting:e}]),B([c]),w],ngContentSelectors:j,decls:3,vars:1,consts:[["defaultContent",""],[4,"ngTemplateOutlet"]],template:function(i,n){i&1&&(C(),S(0,re,1,0,"ng-template",null,0,vt),D(2,ce,1,1,"ng-container")),i&2&&(h(2),N(n.shouldRender()?2:-1))},dependencies:[G,A],encapsulation:2,changeDetection:0})}return e})(),ve={root:"p-tabpanels"},jt=(()=>{class e extends k{name="tabpanels";classes=ve;static \u0275fac=(()=>{let t;return function(n){return(t||(t=u(e)))(n||e)}})();static \u0275prov=T({token:e,factory:e.\u0275fac})}return e})();var Ht=new _("TABPANELS_INSTANCE"),Qe=(()=>{class e extends F{componentName="TabPanels";$pcTabPanels=o(Ht,{optional:!0,skipSelf:!0})??void 0;bindDirectiveInstance=o(c,{self:!0});_componentStyle=o(jt);onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptms(["host","root"]))}static \u0275fac=(()=>{let t;return function(n){return(t||(t=u(e)))(n||e)}})();static \u0275cmp=x({type:e,selectors:[["p-tabpanels"]],hostVars:3,hostBindings:function(i,n){i&2&&(m("role","presentation"),d(n.cx("root")))},features:[M([jt,{provide:Ht,useExisting:e},{provide:E,useExisting:e}]),B([c]),w],ngContentSelectors:j,decls:1,vars:0,template:function(i,n){i&1&&(C(),I(0))},dependencies:[R,A],encapsulation:2,changeDetection:0})}return e})();var Qt=class e{constructor(){this.tabs=o(H,{self:!0});this.router=o(Tt);this.route=o(yt);this.appUrlTabs=b.required();this.requested=It(this.route.queryParamMap.pipe(st(s=>s.get("tab"))));Q(()=>{let s=this.shownInUrl();ht(()=>this.tabs.value.set(s))}),Ct(this.tabs.value).pipe(Nt()).subscribe(s=>this.writeUrl(s))}shownInUrl(){let s=this.appUrlTabs();return(s.find(t=>t.id===this.requested())??s[0]).id}writeUrl(s){s!==this.shownInUrl()&&this.router.navigate([],{relativeTo:this.route,queryParams:{tab:s===this.appUrlTabs()[0].id?null:s}})}static{this.\u0275fac=function(t){return new(t||e)}}static{this.\u0275dir=lt({type:e,selectors:[["p-tabs","appUrlTabs",""]],hostAttrs:[1,"shng-url-tabs"],inputs:{appUrlTabs:[1,"appUrlTabs"]}})}};export{H as a,pe as b,He as c,Ke as d,Qe as e,Qt as f};
