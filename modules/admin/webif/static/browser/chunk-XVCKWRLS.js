import{a as ve,b as we,e as Rt}from"./chunk-QC7HWX7M.js";import{g as At}from"./chunk-S5CDANH6.js";import{J as Ce,L as Te,e as ae}from"./chunk-H3IVEHCM.js";import{$a as xe,Ha as Ht,I as ce,Ia as Z,K as de,L as he,La as B,Na as N,Oa as G,Pa as v,Qa as et,R as Et,Ra as at,Sa as _e,U as pe,V as ue,W as fe,Wa as ye,_ as q,ba as qt,ca as Nt,da as me,fa as Ct,j as se,k as re,ka as ft,l as Ft,m as le,n as Bt,oa as lt,q as rt,qa as mt,sa as Zt,u as kt,ua as ge,wa as be,za as Pt}from"./chunk-4V7SELBZ.js";import{$b as Ot,$c as w,Hb as a,I as J,Ib as ht,Ic as St,Jb as pt,Kb as ut,Lb as Ut,Mb as Qt,Nb as tt,Ob as A,Oc as Q,Pb as R,Qb as vt,Rb as te,Sb as ee,Sc as x,Vb as _t,W as Yt,X as E,Xb as _,Y as W,Ya as f,Yb as yt,Zb as xt,_ as O,_b as Dt,a as X,aa as d,ac as M,ad as st,b as $t,bc as V,fb as Tt,fc as wt,ga as Xt,gc as ie,ha as Kt,hb as Jt,ia as L,ic as Mt,jc as C,kb as S,lb as $,mb as ot,na as nt,oa as zt,ob as U,p as K,pb as m,qb as T,ra as gt,ua as bt,v as it,vc as F,wa as p,wc as ne,xc as Vt,yb as z,yc as It,zc as oe}from"./chunk-WQFWDKQC.js";var Ie=class e{constructor(){this.http=d(ae);this.appConfig=d(Ce);this.log=d(Te)}CheckEvalData(r){let i=this.appConfig.apiUrl+"services/evalcheck/";return this.http.put(i,r).pipe(it(n=>{let o=n;if(o)return o;this.log.log("ServicesApiService.CheckEvalData","fail: undefined result")}),J(n=>(this.log.error("ServicesApiService.CheckEvalData: Could not set plugin config data - "+n.error.error),K({}))))}CheckYamlText(r){let i=this.appConfig.apiUrl+"services/yamlcheck/";return this.http.put(i,r,{responseType:"text"}).pipe(it(n=>{let o=n;return o||(this.log.log("ServicesApiService.CheckYamlText","fail: undefined result"),"")}),J(n=>(this.log.error("ServicesApiService.CheckYamlText: Could not set plugin config data - "+n.error.error),K({}))))}ConvertToYamlText(r){let i=this.appConfig.apiUrl+"services/yamlconvert/";return this.http.put(i,r,{responseType:"text"}).pipe(it(n=>{let o=n;if(o)return o;this.log.log("ServicesApiService.ConvertToYamlText","fail: undefined result")}),J(n=>(this.log.error("ServicesApiService.ConvertToYamlText: Could not set plugin config data - "+n.error.error),K({}))))}getCacheOrphans(){let t=this.appConfig.apiUrl+"services/cachecheck/";return this.http.get(t).pipe(J(i=>(this.log.error("ServicesApiService (getCacheOrphans): Could not read cache orphans data - "+i.error.error),K({}))))}deleteCacheFile(r){let i=this.appConfig.apiUrl+"services/cachefile_delete?filename="+encodeURIComponent(r);return this.http.put(i,"xxx").pipe(it(n=>{let o=n;if(o)return o;this.log.log("ServicesApiService.deleteCacheFile","fail: undefined result")}),J(n=>(this.log.error("ServicesApiService.deleteCacheFile: Could not set plugin config data - "+n.error.error),K({}))))}hashPassword(r){let t=this.appConfig.apiUrl+"services/hashpassword/";return this.http.put(t,r).pipe(it(i=>i?.hash??null),J(i=>(this.log.error("ServicesApiService.hashPassword: Could not create password hash - "+i.message),K(null))))}checkPassword(r,t){let i=this.appConfig.apiUrl+"services/checkpassword/";return this.http.put(i,{password:r,hash:t}).pipe(it(n=>n?.match===!0),J(n=>(this.log.error("ServicesApiService.checkPassword: Could not check password - "+n.message),K(!1))))}generateSecret(){let r=this.appConfig.apiUrl+"services/generatesecret/";return this.http.put(r,null).pipe(it(t=>t?.secret??null),J(t=>(this.log.error("ServicesApiService.generateSecret: Could not create secret - "+t.message),K(null))))}static{this.\u0275fac=function(t){return new(t||e)}}static{this.\u0275prov=E({token:e,factory:e.\u0275fac,providedIn:"root"})}};var jt=(()=>{class e extends G{modelValue=gt(void 0);$filled=Q(()=>ce(this.modelValue()));writeModelValue(t){this.modelValue.set(t)}static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275dir=ot({type:e,features:[m]})}return e})();var Se=`
    .p-inputtext {
        font-family: inherit;
        font-feature-settings: inherit;
        font-size: 1rem;
        color: dt('inputtext.color');
        background: dt('inputtext.background');
        padding-block: dt('inputtext.padding.y');
        padding-inline: dt('inputtext.padding.x');
        border: 1px solid dt('inputtext.border.color');
        transition:
            background dt('inputtext.transition.duration'),
            color dt('inputtext.transition.duration'),
            border-color dt('inputtext.transition.duration'),
            outline-color dt('inputtext.transition.duration'),
            box-shadow dt('inputtext.transition.duration');
        appearance: none;
        border-radius: dt('inputtext.border.radius');
        outline-color: transparent;
        box-shadow: dt('inputtext.shadow');
    }

    .p-inputtext:enabled:hover {
        border-color: dt('inputtext.hover.border.color');
    }

    .p-inputtext:enabled:focus {
        border-color: dt('inputtext.focus.border.color');
        box-shadow: dt('inputtext.focus.ring.shadow');
        outline: dt('inputtext.focus.ring.width') dt('inputtext.focus.ring.style') dt('inputtext.focus.ring.color');
        outline-offset: dt('inputtext.focus.ring.offset');
    }

    .p-inputtext.p-invalid {
        border-color: dt('inputtext.invalid.border.color');
    }

    .p-inputtext.p-variant-filled {
        background: dt('inputtext.filled.background');
    }

    .p-inputtext.p-variant-filled:enabled:hover {
        background: dt('inputtext.filled.hover.background');
    }

    .p-inputtext.p-variant-filled:enabled:focus {
        background: dt('inputtext.filled.focus.background');
    }

    .p-inputtext:disabled {
        opacity: 1;
        background: dt('inputtext.disabled.background');
        color: dt('inputtext.disabled.color');
    }

    .p-inputtext::placeholder {
        color: dt('inputtext.placeholder.color');
    }

    .p-inputtext.p-invalid::placeholder {
        color: dt('inputtext.invalid.placeholder.color');
    }

    .p-inputtext-sm {
        font-size: dt('inputtext.sm.font.size');
        padding-block: dt('inputtext.sm.padding.y');
        padding-inline: dt('inputtext.sm.padding.x');
    }

    .p-inputtext-lg {
        font-size: dt('inputtext.lg.font.size');
        padding-block: dt('inputtext.lg.padding.y');
        padding-inline: dt('inputtext.lg.padding.x');
    }

    .p-inputtext-fluid {
        width: 100%;
    }
`;var qe=`
    ${Se}

    /* For PrimeNG */
   .p-inputtext.ng-invalid.ng-dirty {
        border-color: dt('inputtext.invalid.border.color');
    }

    .p-inputtext.ng-invalid.ng-dirty::placeholder {
        color: dt('inputtext.invalid.placeholder.color');
    }
`,Ze={root:({instance:e})=>["p-inputtext p-component",{"p-filled":e.$filled(),"p-inputtext-sm":e.pSize==="small","p-inputtext-lg":e.pSize==="large","p-invalid":e.invalid(),"p-variant-filled":e.$variant()==="filled","p-inputtext-fluid":e.hasFluid}]},ke=(()=>{class e extends B{name="inputtext";style=qe;classes=Ze;static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275prov=E({token:e,factory:e.\u0275fac})}return e})();var Ee=new O("INPUTTEXT_INSTANCE"),Tn=(()=>{class e extends jt{componentName="InputText";hostName="";ptInputText=x();pInputTextPT=x();pInputTextUnstyled=x();bindDirectiveInstance=d(v,{self:!0});$pcInputText=d(Ee,{optional:!0,skipSelf:!0})??void 0;ngControl=d(Rt,{optional:!0,self:!0});pcFluid=d(xe,{optional:!0,host:!0,skipSelf:!0});pSize;variant=x();fluid=x(void 0,{transform:w});invalid=x(void 0,{transform:w});$variant=Q(()=>this.variant()||this.config.inputStyle()||this.config.inputVariant());_componentStyle=d(ke);constructor(){super(),bt(()=>{let t=this.ptInputText()||this.pInputTextPT();t&&this.directivePT.set(t)}),bt(()=>{this.pInputTextUnstyled()&&this.directiveUnstyled.set(this.pInputTextUnstyled())})}onAfterViewInit(){this.writeModelValue(this.ngControl?.value??this.el.nativeElement.value),this.cd.detectChanges()}onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptm("root"))}onDoCheck(){this.writeModelValue(this.ngControl?.value??this.el.nativeElement.value)}onInput(){this.writeModelValue(this.ngControl?.value??this.el.nativeElement.value)}get hasFluid(){return this.fluid()??!!this.pcFluid}get dataP(){return this.cn({invalid:this.invalid(),fluid:this.hasFluid,filled:this.$variant()==="filled",[this.pSize]:this.pSize})}static \u0275fac=function(i){return new(i||e)};static \u0275dir=ot({type:e,selectors:[["","pInputText",""]],hostVars:3,hostBindings:function(i,n){i&1&&_t("input",function(){return n.onInput()}),i&2&&(z("data-p",n.dataP),C(n.cx("root")))},inputs:{hostName:"hostName",ptInputText:[1,"ptInputText"],pInputTextPT:[1,"pInputTextPT"],pInputTextUnstyled:[1,"pInputTextUnstyled"],pSize:"pSize",variant:[1,"variant"],fluid:[1,"fluid"],invalid:[1,"invalid"]},features:[F([ke,{provide:Ee,useExisting:e},{provide:N,useExisting:e}]),U([v]),m]})}return e})(),wn=(()=>{class e{static \u0275fac=function(i){return new(i||e)};static \u0275mod=$({type:e});static \u0275inj=W({})}return e})();var Le=`
    .p-tooltip {
        position: absolute;
        display: none;
        max-width: dt('tooltip.max.width');
    }

    .p-tooltip-right,
    .p-tooltip-left {
        padding: 0 dt('tooltip.gutter');
    }

    .p-tooltip-top,
    .p-tooltip-bottom {
        padding: dt('tooltip.gutter') 0;
    }

    .p-tooltip-text {
        white-space: pre-line;
        word-break: break-word;
        background: dt('tooltip.background');
        color: dt('tooltip.color');
        padding: dt('tooltip.padding');
        box-shadow: dt('tooltip.shadow');
        border-radius: dt('tooltip.border.radius');
    }

    .p-tooltip-arrow {
        position: absolute;
        width: 0;
        height: 0;
        border-color: transparent;
        border-style: solid;
    }

    .p-tooltip-right .p-tooltip-arrow {
        margin-top: calc(-1 * dt('tooltip.gutter'));
        border-width: dt('tooltip.gutter') dt('tooltip.gutter') dt('tooltip.gutter') 0;
        border-right-color: dt('tooltip.background');
    }

    .p-tooltip-left .p-tooltip-arrow {
        margin-top: calc(-1 * dt('tooltip.gutter'));
        border-width: dt('tooltip.gutter') 0 dt('tooltip.gutter') dt('tooltip.gutter');
        border-left-color: dt('tooltip.background');
    }

    .p-tooltip-top .p-tooltip-arrow {
        margin-left: calc(-1 * dt('tooltip.gutter'));
        border-width: dt('tooltip.gutter') dt('tooltip.gutter') 0 dt('tooltip.gutter');
        border-top-color: dt('tooltip.background');
        border-bottom-color: dt('tooltip.background');
    }

    .p-tooltip-bottom .p-tooltip-arrow {
        margin-left: calc(-1 * dt('tooltip.gutter'));
        border-width: 0 dt('tooltip.gutter') dt('tooltip.gutter') dt('tooltip.gutter');
        border-top-color: dt('tooltip.background');
        border-bottom-color: dt('tooltip.background');
    }
`;var Ge={root:"p-tooltip p-component",arrow:"p-tooltip-arrow",text:"p-tooltip-text"},ze=(()=>{class e extends B{name="tooltip";style=Le;classes=Ge;static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275prov=E({token:e,factory:e.\u0275fac})}return e})();var De=new O("TOOLTIP_INSTANCE"),An=(()=>{class e extends G{zone;viewContainer;componentName="Tooltip";$pcTooltip=d(De,{optional:!0,skipSelf:!0})??void 0;tooltipPosition;tooltipEvent="hover";positionStyle;tooltipStyleClass;tooltipZIndex;escape=!0;showDelay;hideDelay;life;positionTop;positionLeft;autoHide=!0;fitContent=!0;hideOnEscape=!0;showOnEllipsis=!1;content;get disabled(){return this._disabled}set disabled(t){this._disabled=t,this.deactivate()}tooltipOptions;appendTo=x(void 0);$appendTo=Q(()=>this.appendTo()||this.config.overlayAppendTo());_tooltipOptions={tooltipLabel:null,tooltipPosition:"right",tooltipEvent:"hover",appendTo:"body",positionStyle:null,tooltipStyleClass:null,tooltipZIndex:"auto",escape:!0,disabled:null,showDelay:null,hideDelay:null,positionTop:null,positionLeft:null,life:null,autoHide:!0,hideOnEscape:!0,showOnEllipsis:!1,id:Pt("pn_id_")+"_tooltip"};_disabled;container;styleClass;tooltipText;rootPTClasses="";showTimeout;hideTimeout;active;mouseEnterListener;mouseLeaveListener;containerMouseleaveListener;clickListener;focusListener;blurListener;touchStartListener;touchEndListener;documentTouchListener;documentEscapeListener;scrollHandler;resizeListener;_componentStyle=d(ze);interactionInProgress=!1;ptTooltip=x();pTooltipPT=x();pTooltipUnstyled=x();constructor(t,i){super(),this.zone=t,this.viewContainer=i,bt(()=>{let n=this.ptTooltip()||this.pTooltipPT();n&&this.directivePT.set(n)}),bt(()=>{this.pTooltipUnstyled()&&this.directiveUnstyled.set(this.pTooltipUnstyled())})}onAfterViewInit(){kt(this.platformId)&&this.zone.runOutsideAngular(()=>{let t=this.getOption("tooltipEvent");if((t==="hover"||t==="both")&&(this.mouseEnterListener=this.onMouseEnter.bind(this),this.mouseLeaveListener=this.onMouseLeave.bind(this),this.clickListener=this.onInputClick.bind(this),this.el.nativeElement.addEventListener("mouseenter",this.mouseEnterListener),this.el.nativeElement.addEventListener("click",this.clickListener),this.el.nativeElement.addEventListener("mouseleave",this.mouseLeaveListener),this.touchStartListener=this.onTouchStart.bind(this),this.touchEndListener=this.onTouchEnd.bind(this),this.el.nativeElement.addEventListener("touchstart",this.touchStartListener,{passive:!0}),this.el.nativeElement.addEventListener("touchend",this.touchEndListener,{passive:!0})),t==="focus"||t==="both"){this.focusListener=this.onFocus.bind(this),this.blurListener=this.onBlur.bind(this);let i=this.el.nativeElement.querySelector(".p-component");i||(i=this.getTarget(this.el.nativeElement)),i.addEventListener("focus",this.focusListener),i.addEventListener("blur",this.blurListener)}})}onChanges(t){t.tooltipPosition&&this.setOption({tooltipPosition:t.tooltipPosition.currentValue}),t.tooltipEvent&&this.setOption({tooltipEvent:t.tooltipEvent.currentValue}),t.appendTo&&this.setOption({appendTo:t.appendTo.currentValue}),t.positionStyle&&this.setOption({positionStyle:t.positionStyle.currentValue}),t.tooltipStyleClass&&this.setOption({tooltipStyleClass:t.tooltipStyleClass.currentValue}),t.tooltipZIndex&&this.setOption({tooltipZIndex:t.tooltipZIndex.currentValue}),t.escape&&this.setOption({escape:t.escape.currentValue}),t.showDelay&&this.setOption({showDelay:t.showDelay.currentValue}),t.hideDelay&&this.setOption({hideDelay:t.hideDelay.currentValue}),t.life&&this.setOption({life:t.life.currentValue}),t.positionTop&&this.setOption({positionTop:t.positionTop.currentValue}),t.positionLeft&&this.setOption({positionLeft:t.positionLeft.currentValue}),t.disabled&&this.setOption({disabled:t.disabled.currentValue}),t.content&&(this.setOption({tooltipLabel:t.content.currentValue}),this.active&&(t.content.currentValue?this.container&&this.container.offsetParent?(this.updateText(),this.align()):this.show():this.hide())),t.autoHide&&this.setOption({autoHide:t.autoHide.currentValue}),t.showOnEllipsis&&this.setOption({showOnEllipsis:t.showOnEllipsis.currentValue}),t.id&&this.setOption({id:t.id.currentValue}),t.tooltipOptions&&(this._tooltipOptions=X(X({},this._tooltipOptions),t.tooltipOptions.currentValue),this.deactivate(),this.active&&(this.getOption("tooltipLabel")?this.container&&this.container.offsetParent?(this.updateText(),this.align()):this.show():this.hide()))}isAutoHide(){return this.getOption("autoHide")}onMouseEnter(t){!this.container&&!this.showTimeout&&this.activate()}onMouseLeave(t){this.isAutoHide()?this.deactivate():!(Et(t.relatedTarget,"p-tooltip")||Et(t.relatedTarget,"p-tooltip-text")||Et(t.relatedTarget,"p-tooltip-arrow"))&&this.deactivate()}onTouchStart(t){!this.container&&!this.showTimeout&&(this.activate(),this.isAutoHide()||this.bindDocumentTouchListener())}onTouchEnd(t){this.isAutoHide()&&this.deactivate()}bindDocumentTouchListener(){this.documentTouchListener||(this.documentTouchListener=this.renderer.listen("document","touchstart",t=>{this.container&&!this.container.contains(t.target)&&!this.el.nativeElement.contains(t.target)&&(this.deactivate(),this.unbindDocumentTouchListener())}))}unbindDocumentTouchListener(){this.documentTouchListener&&(this.documentTouchListener(),this.documentTouchListener=null)}onFocus(t){this.activate()}onBlur(t){this.deactivate()}onInputClick(t){this.deactivate()}hasEllipsis(){let t=this.el.nativeElement;return t.offsetWidth<t.scrollWidth||t.offsetHeight<t.scrollHeight}activate(){if(!this.interactionInProgress){if(this.getOption("showOnEllipsis")&&!this.hasEllipsis())return;if(this.active=!0,this.clearHideTimeout(),this.getOption("showDelay")?this.showTimeout=setTimeout(()=>{this.show()},this.getOption("showDelay")):this.show(),this.getOption("life")){let t=this.getOption("showDelay")?this.getOption("life")+this.getOption("showDelay"):this.getOption("life");this.hideTimeout=setTimeout(()=>{this.hide()},t)}this.getOption("hideOnEscape")&&(this.documentEscapeListener=this.renderer.listen("document","keydown.escape",()=>{this.deactivate(),this.documentEscapeListener?.()})),this.interactionInProgress=!0}}deactivate(){this.interactionInProgress=!1,this.active=!1,this.clearShowTimeout(),this.getOption("hideDelay")?(this.clearHideTimeout(),this.hideTimeout=setTimeout(()=>{this.hide()},this.getOption("hideDelay"))):this.hide(),this.documentEscapeListener&&this.documentEscapeListener()}create(){this.container&&(this.clearHideTimeout(),this.remove()),this.container=Nt("div",{class:this.cx("root"),"p-bind":this.ptm("root"),"data-pc-section":"root"}),this.container.setAttribute("role","tooltip");let t=Nt("div",{class:this.cx("arrow"),"p-bind":this.ptm("arrow"),"data-pc-section":"arrow"});this.container.appendChild(t),this.tooltipText=Nt("div",{class:this.cx("text"),"p-bind":this.ptm("text"),"data-pc-section":"text"}),this.updateText(),this.getOption("positionStyle")&&(this.container.style.position=this.getOption("positionStyle")),this.container.appendChild(this.tooltipText),this.getOption("appendTo")==="body"?document.body.appendChild(this.container):this.getOption("appendTo")==="target"?qt(this.container,this.el.nativeElement):qt(this.getOption("appendTo"),this.container),this.container.style.display="none",this.fitContent&&(this.container.style.width="fit-content"),this.isAutoHide()?this.container.style.pointerEvents="none":(this.container.style.pointerEvents="unset",this.bindContainerMouseleaveListener())}bindContainerMouseleaveListener(){if(!this.containerMouseleaveListener){let t=this.container??this.container.nativeElement;this.containerMouseleaveListener=this.renderer.listen(t,"mouseleave",i=>{this.deactivate()})}}unbindContainerMouseleaveListener(){this.containerMouseleaveListener&&(this.bindContainerMouseleaveListener(),this.containerMouseleaveListener=null)}show(){if(!this.getOption("tooltipLabel")||this.getOption("disabled"))return;this.create(),this.el.nativeElement.closest("p-dialog")?setTimeout(()=>{this.container&&(this.container.style.display="inline-block"),this.container&&this.align()},100):(this.container.style.display="inline-block",this.align()),me(this.container,250),this.getOption("tooltipZIndex")==="auto"?At.set("tooltip",this.container,this.config.zIndex.tooltip):this.container.style.zIndex=this.getOption("tooltipZIndex"),this.bindDocumentResizeListener(),this.bindScrollListener()}hide(){this.getOption("tooltipZIndex")==="auto"&&At.clear(this.container),this.remove()}updateText(){let t=this.getOption("tooltipLabel");if(t&&typeof t.createEmbeddedView=="function"){let i=this.viewContainer.createEmbeddedView(t);i.detectChanges(),i.rootNodes.forEach(n=>this.tooltipText.appendChild(n))}else this.getOption("escape")?(this.tooltipText.innerHTML="",this.tooltipText.appendChild(document.createTextNode(t))):this.tooltipText.innerHTML=t}align(){let t=this.getOption("tooltipPosition"),n={top:[this.alignTop,this.alignBottom,this.alignRight,this.alignLeft],bottom:[this.alignBottom,this.alignTop,this.alignRight,this.alignLeft],left:[this.alignLeft,this.alignRight,this.alignTop,this.alignBottom],right:[this.alignRight,this.alignLeft,this.alignTop,this.alignBottom]}[t]||[];for(let[o,s]of n.entries())if(o===0)s.call(this);else if(this.isOutOfBounds())s.call(this);else break}getHostOffset(){if(this.getOption("appendTo")==="body"||this.getOption("appendTo")==="target"){let t=this.el.nativeElement.getBoundingClientRect(),i=t.left+ue(),n=t.top+fe();return{left:i,top:n}}else return{left:0,top:0}}get activeElement(){return this.el.nativeElement.nodeName.startsWith("P-")?Ct(this.el.nativeElement,".p-component"):this.el.nativeElement}alignRight(){this.preAlign("right");let t=this.activeElement,i=q(t),n=(lt(t)-lt(this.container))/2;this.alignTooltip(i,n);let o=this.getArrowElement();o.style.top="50%",o.style.right=null,o.style.bottom=null,o.style.left="0"}alignLeft(){this.preAlign("left");let t=this.getArrowElement(),i=q(this.container),n=(lt(this.el.nativeElement)-lt(this.container))/2;this.alignTooltip(-i,n),t.style.top="50%",t.style.right="0",t.style.bottom=null,t.style.left=null}alignTop(){this.preAlign("top");let t=this.getArrowElement(),i=this.getHostOffset(),n=q(this.container),o=(q(this.el.nativeElement)-q(this.container))/2,s=lt(this.container);this.alignTooltip(o,-s);let l=i.left-this.getHostOffset().left+n/2;t.style.top=null,t.style.right=null,t.style.bottom="0",t.style.left=l+"px"}getArrowElement(){return Ct(this.container,'[data-pc-section="arrow"]')}alignBottom(){this.preAlign("bottom");let t=this.getArrowElement(),i=q(this.container),n=this.getHostOffset(),o=(q(this.el.nativeElement)-q(this.container))/2,s=lt(this.el.nativeElement);this.alignTooltip(o,s);let l=n.left-this.getHostOffset().left+i/2;t.style.top="0",t.style.right=null,t.style.bottom=null,t.style.left=l+"px"}alignTooltip(t,i){let n=this.getHostOffset(),o=n.left+t,s=n.top+i;this.container.style.left=o+this.getOption("positionLeft")+"px",this.container.style.top=s+this.getOption("positionTop")+"px"}setOption(t){this._tooltipOptions=X(X({},this._tooltipOptions),t)}getOption(t){return this._tooltipOptions[t]}getTarget(t){return Et(t,"p-inputwrapper")?Ct(t,"input"):t}preAlign(t){this.container.style.left="-999px",this.container.style.top="-999px",this.container.className=this.cn(this.cx("root"),this.ptm("root")?.class,"p-tooltip-"+t,this.getOption("tooltipStyleClass"))}isOutOfBounds(){let t=this.container.getBoundingClientRect(),i=t.top,n=t.left,o=q(this.container),s=lt(this.container),l=pe();return n+o>l.width||n<0||i<0||i+s>l.height}onWindowResize(t){this.hide()}bindDocumentResizeListener(){this.zone.runOutsideAngular(()=>{this.resizeListener=this.onWindowResize.bind(this),window.addEventListener("resize",this.resizeListener)})}unbindDocumentResizeListener(){this.resizeListener&&(window.removeEventListener("resize",this.resizeListener),this.resizeListener=null)}bindScrollListener(){this.scrollHandler||(this.scrollHandler=new ye(this.el.nativeElement,()=>{this.container&&this.hide()})),this.scrollHandler.bindScrollListener()}unbindScrollListener(){this.scrollHandler&&this.scrollHandler.unbindScrollListener()}unbindEvents(){let t=this.getOption("tooltipEvent");if((t==="hover"||t==="both")&&(this.el.nativeElement.removeEventListener("mouseenter",this.mouseEnterListener),this.el.nativeElement.removeEventListener("mouseleave",this.mouseLeaveListener),this.el.nativeElement.removeEventListener("click",this.clickListener),this.el.nativeElement.removeEventListener("touchstart",this.touchStartListener),this.el.nativeElement.removeEventListener("touchend",this.touchEndListener),this.unbindDocumentTouchListener()),t==="focus"||t==="both"){let i=this.el.nativeElement.querySelector(".p-component");i||(i=this.getTarget(this.el.nativeElement)),i.removeEventListener("focus",this.focusListener),i.removeEventListener("blur",this.blurListener)}this.unbindDocumentResizeListener()}remove(){this.container&&this.container.parentElement&&(this.getOption("appendTo")==="body"?document.body.removeChild(this.container):this.getOption("appendTo")==="target"?this.el.nativeElement.removeChild(this.container):be(this.getOption("appendTo"),this.container)),this.unbindDocumentResizeListener(),this.unbindScrollListener(),this.unbindContainerMouseleaveListener(),this.unbindDocumentTouchListener(),this.clearTimeouts(),this.container=null,this.scrollHandler=null}clearShowTimeout(){this.showTimeout&&(clearTimeout(this.showTimeout),this.showTimeout=null)}clearHideTimeout(){this.hideTimeout&&(clearTimeout(this.hideTimeout),this.hideTimeout=null)}clearTimeouts(){this.clearShowTimeout(),this.clearHideTimeout()}onDestroy(){this.unbindEvents(),this.container&&At.clear(this.container),this.remove(),this.scrollHandler&&(this.scrollHandler.destroy(),this.scrollHandler=null),this.documentEscapeListener&&this.documentEscapeListener()}static \u0275fac=function(i){return new(i||e)(Tt(zt),Tt(Jt))};static \u0275dir=ot({type:e,selectors:[["","pTooltip",""]],inputs:{tooltipPosition:"tooltipPosition",tooltipEvent:"tooltipEvent",positionStyle:"positionStyle",tooltipStyleClass:"tooltipStyleClass",tooltipZIndex:"tooltipZIndex",escape:[2,"escape","escape",w],showDelay:[2,"showDelay","showDelay",st],hideDelay:[2,"hideDelay","hideDelay",st],life:[2,"life","life",st],positionTop:[2,"positionTop","positionTop",st],positionLeft:[2,"positionLeft","positionLeft",st],autoHide:[2,"autoHide","autoHide",w],fitContent:[2,"fitContent","fitContent",w],hideOnEscape:[2,"hideOnEscape","hideOnEscape",w],showOnEllipsis:[2,"showOnEllipsis","showOnEllipsis",w],content:[0,"pTooltip","content"],disabled:[0,"tooltipDisabled","disabled"],tooltipOptions:"tooltipOptions",appendTo:[1,"appendTo"],ptTooltip:[1,"ptTooltip"],pTooltipPT:[1,"pTooltipPT"],pTooltipUnstyled:[1,"pTooltipUnstyled"]},features:[F([ze,{provide:De,useExisting:e},{provide:N,useExisting:e}]),m]})}return e})(),Rn=(()=>{class e{static \u0275fac=function(i){return new(i||e)};static \u0275mod=$({type:e});static \u0275inj=W({imports:[et,et]})}return e})();var Ye=["data-p-icon","blank"],Un=(()=>{class e extends at{static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275cmp=S({type:e,selectors:[["","data-p-icon","blank"]],features:[m],attrs:Ye,decls:1,vars:0,consts:[["width","1","height","1","fill","currentColor","fill-opacity","0"]],template:function(i,n){i&1&&(L(),tt(0,"rect",0))},encapsulation:2})}return e})();var Xe=["data-p-icon","chevron-down"],Zn=(()=>{class e extends at{static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275cmp=S({type:e,selectors:[["","data-p-icon","chevron-down"]],features:[m],attrs:Xe,decls:1,vars:0,consts:[["d","M7.01744 10.398C6.91269 10.3985 6.8089 10.378 6.71215 10.3379C6.61541 10.2977 6.52766 10.2386 6.45405 10.1641L1.13907 4.84913C1.03306 4.69404 0.985221 4.5065 1.00399 4.31958C1.02276 4.13266 1.10693 3.95838 1.24166 3.82747C1.37639 3.69655 1.55301 3.61742 1.74039 3.60402C1.92777 3.59062 2.11386 3.64382 2.26584 3.75424L7.01744 8.47394L11.769 3.75424C11.9189 3.65709 12.097 3.61306 12.2748 3.62921C12.4527 3.64535 12.6199 3.72073 12.7498 3.84328C12.8797 3.96582 12.9647 4.12842 12.9912 4.30502C13.0177 4.48162 12.9841 4.662 12.8958 4.81724L7.58083 10.1322C7.50996 10.2125 7.42344 10.2775 7.32656 10.3232C7.22968 10.3689 7.12449 10.3944 7.01744 10.398Z","fill","currentColor"]],template:function(i,n){i&1&&(L(),tt(0,"path",0))},encapsulation:2})}return e})();var Ke=["data-p-icon","search"],Kn=(()=>{class e extends at{pathId;onInit(){this.pathId="url(#"+Pt()+")"}static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275cmp=S({type:e,selectors:[["","data-p-icon","search"]],features:[m],attrs:Ke,decls:5,vars:2,consts:[["fill-rule","evenodd","clip-rule","evenodd","d","M2.67602 11.0265C3.6661 11.688 4.83011 12.0411 6.02086 12.0411C6.81149 12.0411 7.59438 11.8854 8.32483 11.5828C8.87005 11.357 9.37808 11.0526 9.83317 10.6803L12.9769 13.8241C13.0323 13.8801 13.0983 13.9245 13.171 13.9548C13.2438 13.985 13.3219 14.0003 13.4007 14C13.4795 14.0003 13.5575 13.985 13.6303 13.9548C13.7031 13.9245 13.7691 13.8801 13.8244 13.8241C13.9367 13.7116 13.9998 13.5592 13.9998 13.4003C13.9998 13.2414 13.9367 13.089 13.8244 12.9765L10.6807 9.8328C11.053 9.37773 11.3573 8.86972 11.5831 8.32452C11.8857 7.59408 12.0414 6.81119 12.0414 6.02056C12.0414 4.8298 11.6883 3.66579 11.0268 2.67572C10.3652 1.68564 9.42494 0.913972 8.32483 0.45829C7.22472 0.00260857 6.01418 -0.116618 4.84631 0.115686C3.67844 0.34799 2.60568 0.921393 1.76369 1.76338C0.921698 2.60537 0.348296 3.67813 0.115991 4.84601C-0.116313 6.01388 0.00291375 7.22441 0.458595 8.32452C0.914277 9.42464 1.68595 10.3649 2.67602 11.0265ZM3.35565 2.0158C4.14456 1.48867 5.07206 1.20731 6.02086 1.20731C7.29317 1.20731 8.51338 1.71274 9.41304 2.6124C10.3127 3.51206 10.8181 4.73226 10.8181 6.00457C10.8181 6.95337 10.5368 7.88088 10.0096 8.66978C9.48251 9.45868 8.73328 10.0736 7.85669 10.4367C6.98011 10.7997 6.01554 10.8947 5.08496 10.7096C4.15439 10.5245 3.2996 10.0676 2.62869 9.39674C1.95778 8.72583 1.50089 7.87104 1.31579 6.94046C1.13068 6.00989 1.22568 5.04532 1.58878 4.16874C1.95187 3.29215 2.56675 2.54292 3.35565 2.0158Z","fill","currentColor"],[3,"id"],["width","14","height","14","fill","white"]],template:function(i,n){i&1&&(L(),Ut(0,"g"),tt(1,"path",0),Qt(),Ut(2,"defs")(3,"clipPath",1),tt(4,"rect",2),Qt()()),i&2&&(z("clip-path",n.pathId),f(3),ee("id",n.pathId))},encapsulation:2})}return e})();var Oe=(()=>{class e extends jt{required=x(void 0,{transform:w});invalid=x(void 0,{transform:w});disabled=x(void 0,{transform:w});name=x();_disabled=gt(!1);$disabled=Q(()=>this.disabled()||this._disabled());onModelChange=()=>{};onModelTouched=()=>{};writeDisabledState(t){this._disabled.set(t)}writeControlValue(t,i){}writeValue(t){this.writeControlValue(t,this.writeModelValue.bind(this))}registerOnChange(t){this.onModelChange=t}registerOnTouched(t){this.onModelTouched=t}setDisabledState(t){this.writeDisabledState(t),this.cd.markForCheck()}static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275dir=ot({type:e,inputs:{required:[1,"required"],invalid:[1,"invalid"],disabled:[1,"disabled"],name:[1,"name"]},features:[m]})}return e})();var Je=["data-p-icon","minus"],Me=(()=>{class e extends at{static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275cmp=S({type:e,selectors:[["","data-p-icon","minus"]],features:[m],attrs:Je,decls:1,vars:0,consts:[["d","M13.2222 7.77778H0.777778C0.571498 7.77778 0.373667 7.69584 0.227806 7.54998C0.0819442 7.40412 0 7.20629 0 7.00001C0 6.79373 0.0819442 6.5959 0.227806 6.45003C0.373667 6.30417 0.571498 6.22223 0.777778 6.22223H13.2222C13.4285 6.22223 13.6263 6.30417 13.7722 6.45003C13.9181 6.5959 14 6.79373 14 7.00001C14 7.20629 13.9181 7.40412 13.7722 7.54998C13.6263 7.69584 13.4285 7.77778 13.2222 7.77778Z","fill","currentColor"]],template:function(i,n){i&1&&(L(),tt(0,"path",0))},encapsulation:2})}return e})();var Ve=`
    .p-checkbox {
        position: relative;
        display: inline-flex;
        user-select: none;
        vertical-align: bottom;
        width: dt('checkbox.width');
        height: dt('checkbox.height');
    }

    .p-checkbox-input {
        cursor: pointer;
        appearance: none;
        position: absolute;
        inset-block-start: 0;
        inset-inline-start: 0;
        width: 100%;
        height: 100%;
        padding: 0;
        margin: 0;
        opacity: 0;
        z-index: 1;
        outline: 0 none;
        border: 1px solid transparent;
        border-radius: dt('checkbox.border.radius');
    }

    .p-checkbox-box {
        display: flex;
        justify-content: center;
        align-items: center;
        border-radius: dt('checkbox.border.radius');
        border: 1px solid dt('checkbox.border.color');
        background: dt('checkbox.background');
        width: dt('checkbox.width');
        height: dt('checkbox.height');
        transition:
            background dt('checkbox.transition.duration'),
            color dt('checkbox.transition.duration'),
            border-color dt('checkbox.transition.duration'),
            box-shadow dt('checkbox.transition.duration'),
            outline-color dt('checkbox.transition.duration');
        outline-color: transparent;
        box-shadow: dt('checkbox.shadow');
    }

    .p-checkbox-icon {
        transition-duration: dt('checkbox.transition.duration');
        color: dt('checkbox.icon.color');
        font-size: dt('checkbox.icon.size');
        width: dt('checkbox.icon.size');
        height: dt('checkbox.icon.size');
    }

    .p-checkbox:not(.p-disabled):has(.p-checkbox-input:hover) .p-checkbox-box {
        border-color: dt('checkbox.hover.border.color');
    }

    .p-checkbox-checked .p-checkbox-box {
        border-color: dt('checkbox.checked.border.color');
        background: dt('checkbox.checked.background');
    }

    .p-checkbox-checked .p-checkbox-icon {
        color: dt('checkbox.icon.checked.color');
    }

    .p-checkbox-checked:not(.p-disabled):has(.p-checkbox-input:hover) .p-checkbox-box {
        background: dt('checkbox.checked.hover.background');
        border-color: dt('checkbox.checked.hover.border.color');
    }

    .p-checkbox-checked:not(.p-disabled):has(.p-checkbox-input:hover) .p-checkbox-icon {
        color: dt('checkbox.icon.checked.hover.color');
    }

    .p-checkbox:not(.p-disabled):has(.p-checkbox-input:focus-visible) .p-checkbox-box {
        border-color: dt('checkbox.focus.border.color');
        box-shadow: dt('checkbox.focus.ring.shadow');
        outline: dt('checkbox.focus.ring.width') dt('checkbox.focus.ring.style') dt('checkbox.focus.ring.color');
        outline-offset: dt('checkbox.focus.ring.offset');
    }

    .p-checkbox-checked:not(.p-disabled):has(.p-checkbox-input:focus-visible) .p-checkbox-box {
        border-color: dt('checkbox.checked.focus.border.color');
    }

    .p-checkbox.p-invalid > .p-checkbox-box {
        border-color: dt('checkbox.invalid.border.color');
    }

    .p-checkbox.p-variant-filled .p-checkbox-box {
        background: dt('checkbox.filled.background');
    }

    .p-checkbox-checked.p-variant-filled .p-checkbox-box {
        background: dt('checkbox.checked.background');
    }

    .p-checkbox-checked.p-variant-filled:not(.p-disabled):has(.p-checkbox-input:hover) .p-checkbox-box {
        background: dt('checkbox.checked.hover.background');
    }

    .p-checkbox.p-disabled {
        opacity: 1;
    }

    .p-checkbox.p-disabled .p-checkbox-box {
        background: dt('checkbox.disabled.background');
        border-color: dt('checkbox.checked.disabled.border.color');
    }

    .p-checkbox.p-disabled .p-checkbox-box .p-checkbox-icon {
        color: dt('checkbox.icon.disabled.color');
    }

    .p-checkbox-sm,
    .p-checkbox-sm .p-checkbox-box {
        width: dt('checkbox.sm.width');
        height: dt('checkbox.sm.height');
    }

    .p-checkbox-sm .p-checkbox-icon {
        font-size: dt('checkbox.icon.sm.size');
        width: dt('checkbox.icon.sm.size');
        height: dt('checkbox.icon.sm.size');
    }

    .p-checkbox-lg,
    .p-checkbox-lg .p-checkbox-box {
        width: dt('checkbox.lg.width');
        height: dt('checkbox.lg.height');
    }

    .p-checkbox-lg .p-checkbox-icon {
        font-size: dt('checkbox.icon.lg.size');
        width: dt('checkbox.icon.lg.size');
        height: dt('checkbox.icon.lg.size');
    }
`;var ei=["icon"],ii=["input"],ni=(e,r,t)=>({checked:e,class:r,dataP:t});function oi(e,r){if(e&1&&ut(0,"span",8),e&2){let t=_(3);C(t.cx("icon")),a("ngClass",t.checkboxIcon)("pBind",t.ptm("icon")),z("data-p",t.dataP)}}function si(e,r){if(e&1&&(L(),ut(0,"svg",9)),e&2){let t=_(3);C(t.cx("icon")),a("pBind",t.ptm("icon")),z("data-p",t.dataP)}}function ri(e,r){if(e&1&&(A(0),T(1,oi,1,5,"span",6)(2,si,1,4,"svg",7),R()),e&2){let t=_(2);f(),a("ngIf",t.checkboxIcon),f(),a("ngIf",!t.checkboxIcon)}}function li(e,r){if(e&1&&(L(),ut(0,"svg",10)),e&2){let t=_(2);C(t.cx("icon")),a("pBind",t.ptm("icon")),z("data-p",t.dataP)}}function ai(e,r){if(e&1&&(A(0),T(1,ri,3,2,"ng-container",3)(2,li,1,4,"svg",5),R()),e&2){let t=_();f(),a("ngIf",t.checked),f(),a("ngIf",t._indeterminate())}}function ci(e,r){}function di(e,r){e&1&&T(0,ci,0,0,"ng-template")}var hi=`
    ${Ve}

    /* For PrimeNG */
    p-checkBox.ng-invalid.ng-dirty .p-checkbox-box,
    p-check-box.ng-invalid.ng-dirty .p-checkbox-box,
    p-checkbox.ng-invalid.ng-dirty .p-checkbox-box {
        border-color: dt('checkbox.invalid.border.color');
    }
`,pi={root:({instance:e})=>["p-checkbox p-component",{"p-checkbox-checked p-highlight":e.checked,"p-disabled":e.$disabled(),"p-invalid":e.invalid(),"p-variant-filled":e.$variant()==="filled","p-checkbox-sm p-inputfield-sm":e.size()==="small","p-checkbox-lg p-inputfield-lg":e.size()==="large"}],box:"p-checkbox-box",input:"p-checkbox-input",icon:"p-checkbox-icon"},Fe=(()=>{class e extends B{name="checkbox";style=hi;classes=pi;static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275prov=E({token:e,factory:e.\u0275fac})}return e})();var Be=new O("CHECKBOX_INSTANCE"),ui={provide:we,useExisting:Yt(()=>Ne),multi:!0},Ne=(()=>{class e extends Oe{componentName="Checkbox";hostName="";value;binary;ariaLabelledBy;ariaLabel;tabindex;inputId;inputStyle;styleClass;inputClass;indeterminate=!1;formControl;checkboxIcon;readonly;autofocus;trueValue=!0;falseValue=!1;variant=x();size=x();onChange=new nt;onFocus=new nt;onBlur=new nt;inputViewChild;get checked(){return this._indeterminate()?!1:this.binary?this.modelValue()===this.trueValue:he(this.value,this.modelValue())}_indeterminate=gt(void 0);checkboxIconTemplate;templates;_checkboxIconTemplate;focused=!1;_componentStyle=d(Fe);bindDirectiveInstance=d(v,{self:!0});$pcCheckbox=d(Be,{optional:!0,skipSelf:!0})??void 0;$variant=Q(()=>this.variant()||this.config.inputStyle()||this.config.inputVariant());onAfterContentInit(){this.templates?.forEach(t=>{switch(t.getType()){case"icon":this._checkboxIconTemplate=t.template;break;case"checkboxicon":this._checkboxIconTemplate=t.template;break}})}onChanges(t){t.indeterminate&&this._indeterminate.set(t.indeterminate.currentValue)}onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptms(["host","root"]))}updateModel(t){let i,n=this.injector.get(Rt,null,{optional:!0,self:!0}),o=n&&!this.formControl?n.value:this.modelValue();this.binary?(i=this._indeterminate()?this.trueValue:this.checked?this.falseValue:this.trueValue,this.writeModelValue(i),this.onModelChange(i)):(this.checked||this._indeterminate()?i=o.filter(s=>!de(s,this.value)):i=o?[...o,this.value]:[this.value],this.onModelChange(i),this.writeModelValue(i),this.formControl&&this.formControl.setValue(i)),this._indeterminate()&&this._indeterminate.set(!1),this.onChange.emit({checked:i,originalEvent:t})}handleChange(t){this.readonly||this.updateModel(t)}onInputFocus(t){this.focused=!0,this.onFocus.emit(t)}onInputBlur(t){this.focused=!1,this.onBlur.emit(t),this.onModelTouched()}focus(){this.inputViewChild?.nativeElement.focus()}writeControlValue(t,i){i(t),this.cd.markForCheck()}get dataP(){return this.cn({invalid:this.invalid(),checked:this.checked,disabled:this.$disabled(),filled:this.$variant()==="filled",[this.size()]:this.size()})}static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275cmp=S({type:e,selectors:[["p-checkbox"],["p-checkBox"],["p-check-box"]],contentQueries:function(i,n,o){if(i&1&&Dt(o,ei,4)(o,Ht,4),i&2){let s;M(s=V())&&(n.checkboxIconTemplate=s.first),M(s=V())&&(n.templates=s)}},viewQuery:function(i,n){if(i&1&&Ot(ii,5),i&2){let o;M(o=V())&&(n.inputViewChild=o.first)}},hostVars:6,hostBindings:function(i,n){i&2&&(z("data-p-highlight",n.checked)("data-p-checked",n.checked)("data-p-disabled",n.$disabled())("data-p",n.dataP),C(n.cn(n.cx("root"),n.styleClass)))},inputs:{hostName:"hostName",value:"value",binary:[2,"binary","binary",w],ariaLabelledBy:"ariaLabelledBy",ariaLabel:"ariaLabel",tabindex:[2,"tabindex","tabindex",st],inputId:"inputId",inputStyle:"inputStyle",styleClass:"styleClass",inputClass:"inputClass",indeterminate:[2,"indeterminate","indeterminate",w],formControl:"formControl",checkboxIcon:"checkboxIcon",readonly:[2,"readonly","readonly",w],autofocus:[2,"autofocus","autofocus",w],trueValue:"trueValue",falseValue:"falseValue",variant:[1,"variant"],size:[1,"size"]},outputs:{onChange:"onChange",onFocus:"onFocus",onBlur:"onBlur"},features:[F([ui,Fe,{provide:Be,useExisting:e},{provide:N,useExisting:e}]),U([v]),m],decls:5,vars:26,consts:[["input",""],["type","checkbox",3,"focus","blur","change","checked","pBind"],[3,"pBind"],[4,"ngIf"],[4,"ngTemplateOutlet","ngTemplateOutletContext"],["data-p-icon","minus",3,"class","pBind",4,"ngIf"],[3,"class","ngClass","pBind",4,"ngIf"],["data-p-icon","check",3,"class","pBind",4,"ngIf"],[3,"ngClass","pBind"],["data-p-icon","check",3,"pBind"],["data-p-icon","minus",3,"pBind"]],template:function(i,n){i&1&&(ht(0,"input",1,0),_t("focus",function(s){return n.onInputFocus(s)})("blur",function(s){return n.onInputBlur(s)})("change",function(s){return n.handleChange(s)}),pt(),ht(2,"div",2),T(3,ai,3,2,"ng-container",3)(4,di,1,0,null,4),pt()),i&2&&(Mt(n.inputStyle),C(n.cn(n.cx("input"),n.inputClass)),a("checked",n.checked)("pBind",n.ptm("input")),z("id",n.inputId)("value",n.value)("name",n.name())("tabindex",n.tabindex)("required",n.required()?"":void 0)("readonly",n.readonly?"":void 0)("disabled",n.$disabled()?"":void 0)("aria-labelledby",n.ariaLabelledBy)("aria-label",n.ariaLabel),f(2),C(n.cx("box")),a("pBind",n.ptm("box")),z("data-p",n.dataP),f(),a("ngIf",!n.checkboxIconTemplate&&!n._checkboxIconTemplate),f(),a("ngTemplateOutlet",n.checkboxIconTemplate||n._checkboxIconTemplate)("ngTemplateOutletContext",oe(22,ni,n.checked,n.cx("icon"),n.dataP)))},dependencies:[rt,se,Ft,Bt,Z,ve,Me,et,v],encapsulation:2,changeDetection:0})}return e})(),zo=(()=>{class e{static \u0275fac=function(i){return new(i||e)};static \u0275mod=$({type:e});static \u0275inj=W({imports:[Ne,Z,Z]})}return e})();var Pe=`
    .p-iconfield {
        position: relative;
        display: block;
    }

    .p-inputicon {
        position: absolute;
        top: 50%;
        margin-top: calc(-1 * (dt('icon.size') / 2));
        color: dt('iconfield.icon.color');
        line-height: 1;
        z-index: 1;
    }

    .p-iconfield .p-inputicon:first-child {
        inset-inline-start: dt('form.field.padding.x');
    }

    .p-iconfield .p-inputicon:last-child {
        inset-inline-end: dt('form.field.padding.x');
    }

    .p-iconfield .p-inputtext:not(:first-child),
    .p-iconfield .p-inputwrapper:not(:first-child) .p-inputtext {
        padding-inline-start: calc((dt('form.field.padding.x') * 2) + dt('icon.size'));
    }

    .p-iconfield .p-inputtext:not(:last-child) {
        padding-inline-end: calc((dt('form.field.padding.x') * 2) + dt('icon.size'));
    }

    .p-iconfield:has(.p-inputfield-sm) .p-inputicon {
        font-size: dt('form.field.sm.font.size');
        width: dt('form.field.sm.font.size');
        height: dt('form.field.sm.font.size');
        margin-top: calc(-1 * (dt('form.field.sm.font.size') / 2));
    }

    .p-iconfield:has(.p-inputfield-lg) .p-inputicon {
        font-size: dt('form.field.lg.font.size');
        width: dt('form.field.lg.font.size');
        height: dt('form.field.lg.font.size');
        margin-top: calc(-1 * (dt('form.field.lg.font.size') / 2));
    }
`;var fi=["*"],mi={root:({instance:e})=>["p-iconfield",{"p-iconfield-left":e.iconPosition=="left","p-iconfield-right":e.iconPosition=="right"}]},He=(()=>{class e extends B{name="iconfield";style=Pe;classes=mi;static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275prov=E({token:e,factory:e.\u0275fac})}return e})();var Ae=new O("ICONFIELD_INSTANCE"),Qo=(()=>{class e extends G{componentName="IconField";hostName="";_componentStyle=d(He);$pcIconField=d(Ae,{optional:!0,skipSelf:!0})??void 0;bindDirectiveInstance=d(v,{self:!0});onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptms(["host","root"]))}iconPosition="left";styleClass;static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275cmp=S({type:e,selectors:[["p-iconfield"],["p-iconField"],["p-icon-field"]],hostVars:2,hostBindings:function(i,n){i&2&&C(n.cn(n.cx("root"),n.styleClass))},inputs:{hostName:"hostName",iconPosition:"iconPosition",styleClass:"styleClass"},features:[F([He,{provide:Ae,useExisting:e},{provide:N,useExisting:e}]),U([v]),m],ngContentSelectors:fi,decls:1,vars:0,template:function(i,n){i&1&&(yt(),xt(0))},dependencies:[rt,et],encapsulation:2,changeDetection:0})}return e})();var gi=["*"],bi={root:"p-inputicon"},Re=(()=>{class e extends B{name="inputicon";classes=bi;static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275prov=E({token:e,factory:e.\u0275fac})}return e})(),je=new O("INPUTICON_INSTANCE"),rs=(()=>{class e extends G{componentName="InputIcon";hostName="";styleClass;_componentStyle=d(Re);$pcInputIcon=d(je,{optional:!0,skipSelf:!0})??void 0;bindDirectiveInstance=d(v,{self:!0});onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptms(["host","root"]))}static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275cmp=S({type:e,selectors:[["p-inputicon"],["p-inputIcon"]],hostVars:2,hostBindings:function(i,n){i&2&&C(n.cn(n.cx("root"),n.styleClass))},inputs:{hostName:"hostName",styleClass:"styleClass"},features:[F([Re,{provide:je,useExisting:e},{provide:N,useExisting:e}]),U([v]),m],ngContentSelectors:gi,decls:1,vars:0,template:function(i,n){i&1&&(yt(),xt(0))},dependencies:[rt,Z,et],encapsulation:2,changeDetection:0})}return e})();var We=["content"],vi=["item"],_i=["loader"],yi=["loadericon"],xi=["element"],Ci=["*"],Gt=(e,r)=>({$implicit:e,options:r}),Ti=e=>({numCols:e}),Qe=e=>({options:e}),wi=()=>({styleClass:"p-virtualscroller-loading-icon"}),Ii=(e,r)=>({rows:e,columns:r});function Si(e,r){e&1&&vt(0)}function ki(e,r){if(e&1&&(A(0),T(1,Si,1,0,"ng-container",10),R()),e&2){let t=_(2);f(),a("ngTemplateOutlet",t.contentTemplate||t._contentTemplate)("ngTemplateOutletContext",It(2,Gt,t.loadedItems,t.getContentOptions()))}}function Ei(e,r){e&1&&vt(0)}function Li(e,r){if(e&1&&(A(0),T(1,Ei,1,0,"ng-container",10),R()),e&2){let t=r.$implicit,i=r.index,n=_(3);f(),a("ngTemplateOutlet",n.itemTemplate||n._itemTemplate)("ngTemplateOutletContext",It(2,Gt,t,n.getOptions(i)))}}function zi(e,r){if(e&1&&(ht(0,"div",11,3),T(2,Li,2,5,"ng-container",12),pt()),e&2){let t=_(2);Mt(t.contentStyle),C(t.cn(t.cx("content"),t.contentStyleClass)),a("pBind",t.ptm("content")),f(2),a("ngForOf",t.loadedItems)("ngForTrackBy",t._trackBy)}}function Di(e,r){if(e&1&&ut(0,"div",13),e&2){let t=_(2);C(t.cx("spacer")),a("ngStyle",t.spacerStyle)("pBind",t.ptm("spacer"))}}function Oi(e,r){e&1&&vt(0)}function Mi(e,r){if(e&1&&(A(0),T(1,Oi,1,0,"ng-container",10),R()),e&2){let t=r.index,i=_(4);f(),a("ngTemplateOutlet",i.loaderTemplate||i._loaderTemplate)("ngTemplateOutletContext",Vt(4,Qe,i.getLoaderOptions(t,i.both&&Vt(2,Ti,i.numItemsInViewport.cols))))}}function Vi(e,r){if(e&1&&(A(0),T(1,Mi,2,6,"ng-container",14),R()),e&2){let t=_(3);f(),a("ngForOf",t.loaderArr)}}function Fi(e,r){e&1&&vt(0)}function Bi(e,r){if(e&1&&(A(0),T(1,Fi,1,0,"ng-container",10),R()),e&2){let t=_(4);f(),a("ngTemplateOutlet",t.loaderIconTemplate||t._loaderIconTemplate)("ngTemplateOutletContext",Vt(3,Qe,ne(2,wi)))}}function Ni(e,r){if(e&1&&(L(),ut(0,"svg",15)),e&2){let t=_(4);C(t.cx("loadingIcon")),a("spin",!0)("pBind",t.ptm("loadingIcon"))}}function Pi(e,r){if(e&1&&T(0,Bi,2,5,"ng-container",6)(1,Ni,1,4,"ng-template",null,5,St),e&2){let t=wt(2),i=_(3);a("ngIf",i.loaderIconTemplate||i._loaderIconTemplate)("ngIfElse",t)}}function Hi(e,r){if(e&1&&(ht(0,"div",11),T(1,Vi,2,1,"ng-container",6)(2,Pi,3,2,"ng-template",null,4,St),pt()),e&2){let t=wt(3),i=_(2);C(i.cx("loader")),a("pBind",i.ptm("loader")),f(),a("ngIf",i.loaderTemplate||i._loaderTemplate)("ngIfElse",t)}}function Ai(e,r){if(e&1){let t=te();A(0),ht(1,"div",7,1),_t("scroll",function(n){Xt(t);let o=_();return Kt(o.onContainerScroll(n))}),T(3,ki,2,5,"ng-container",6)(4,zi,3,7,"ng-template",null,2,St)(6,Di,1,4,"div",8)(7,Hi,4,5,"div",9),pt(),R()}if(e&2){let t=wt(5),i=_();f(),C(i.cn(i.cx("root"),i.styleClass)),a("ngStyle",i._style)("pBind",i.ptm("root")),z("id",i._id)("tabindex",i.tabindex),f(2),a("ngIf",i.contentTemplate||i._contentTemplate)("ngIfElse",t),f(3),a("ngIf",i._showSpacer),f(),a("ngIf",!i.loaderDisabled&&i._showLoader&&i.d_loading)}}function Ri(e,r){e&1&&vt(0)}function ji(e,r){if(e&1&&(A(0),T(1,Ri,1,0,"ng-container",10),R()),e&2){let t=_(2);f(),a("ngTemplateOutlet",t.contentTemplate||t._contentTemplate)("ngTemplateOutletContext",It(5,Gt,t.items,It(2,Ii,t._items,t.loadedColumns)))}}function Wi(e,r){if(e&1&&(xt(0),T(1,ji,2,8,"ng-container",16)),e&2){let t=_();f(),a("ngIf",t.contentTemplate||t._contentTemplate)}}var $i=`
.p-virtualscroller {
    position: relative;
    overflow: auto;
    contain: strict;
    transform: translateZ(0);
    will-change: scroll-position;
    outline: 0 none;
}

.p-virtualscroller-content {
    position: absolute;
    top: 0;
    left: 0;
    min-height: 100%;
    min-width: 100%;
    will-change: transform;
}

.p-virtualscroller-spacer {
    position: absolute;
    top: 0;
    left: 0;
    height: 1px;
    width: 1px;
    transform-origin: 0 0;
    pointer-events: none;
}

.p-virtualscroller-loader {
    position: sticky;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    background: dt('virtualscroller.loader.mask.background');
    color: dt('virtualscroller.loader.mask.color');
}

.p-virtualscroller-loader-mask {
    display: flex;
    align-items: center;
    justify-content: center;
}

.p-virtualscroller-loading-icon {
    font-size: dt('virtualscroller.loader.icon.size');
    width: dt('virtualscroller.loader.icon.size');
    height: dt('virtualscroller.loader.icon.size');
}

.p-virtualscroller-horizontal > .p-virtualscroller-content {
    display: flex;
}

.p-virtualscroller-inline .p-virtualscroller-content {
    position: static;
}
`,Ui={root:({instance:e})=>["p-virtualscroller",{"p-virtualscroller-inline":e.inline,"p-virtualscroller-both p-both-scroll":e.both,"p-virtualscroller-horizontal p-horizontal-scroll":e.horizontal}],content:"p-virtualscroller-content",spacer:"p-virtualscroller-spacer",loader:({instance:e})=>["p-virtualscroller-loader",{"p-virtualscroller-loader-mask":!e.loaderTemplate}],loadingIcon:"p-virtualscroller-loading-icon"},$e=(()=>{class e extends B{name="virtualscroller";css=$i;classes=Ui;static \u0275fac=(()=>{let t;return function(n){return(t||(t=p(e)))(n||e)}})();static \u0275prov=E({token:e,factory:e.\u0275fac})}return e})();var Ue=new O("SCROLLER_INSTANCE"),Qi=(()=>{class e extends G{zone;componentName="VirtualScroller";bindDirectiveInstance=d(v,{self:!0});$pcScroller=d(Ue,{optional:!0,skipSelf:!0})??void 0;hostName="";get id(){return this._id}set id(t){this._id=t}get style(){return this._style}set style(t){this._style=t}get styleClass(){return this._styleClass}set styleClass(t){this._styleClass=t}get tabindex(){return this._tabindex}set tabindex(t){this._tabindex=t}get items(){return this._items}set items(t){this._items=t}get itemSize(){return this._itemSize}set itemSize(t){this._itemSize=t}get scrollHeight(){return this._scrollHeight}set scrollHeight(t){this._scrollHeight=t}get scrollWidth(){return this._scrollWidth}set scrollWidth(t){this._scrollWidth=t}get orientation(){return this._orientation}set orientation(t){this._orientation=t}get step(){return this._step}set step(t){this._step=t}get delay(){return this._delay}set delay(t){this._delay=t}get resizeDelay(){return this._resizeDelay}set resizeDelay(t){this._resizeDelay=t}get appendOnly(){return this._appendOnly}set appendOnly(t){this._appendOnly=t}get inline(){return this._inline}set inline(t){this._inline=t}get lazy(){return this._lazy}set lazy(t){this._lazy=t}get disabled(){return this._disabled}set disabled(t){this._disabled=t}get loaderDisabled(){return this._loaderDisabled}set loaderDisabled(t){this._loaderDisabled=t}get columns(){return this._columns}set columns(t){this._columns=t}get showSpacer(){return this._showSpacer}set showSpacer(t){this._showSpacer=t}get showLoader(){return this._showLoader}set showLoader(t){this._showLoader=t}get numToleratedItems(){return this._numToleratedItems}set numToleratedItems(t){this._numToleratedItems=t}get loading(){return this._loading}set loading(t){this._loading=t}get autoSize(){return this._autoSize}set autoSize(t){this._autoSize=t}get trackBy(){return this._trackBy}set trackBy(t){this._trackBy=t}get options(){return this._options}set options(t){this._options=t,t&&typeof t=="object"&&(Object.entries(t).forEach(([i,n])=>this[`_${i}`]!==n&&(this[`_${i}`]=n)),Object.entries(t).forEach(([i,n])=>this[`${i}`]!==n&&(this[`${i}`]=n)))}onLazyLoad=new nt;onScroll=new nt;onScrollIndexChange=new nt;elementViewChild;contentViewChild;height;_id;_style;_styleClass;_tabindex=0;_items;_itemSize=0;_scrollHeight;_scrollWidth;_orientation="vertical";_step=0;_delay=0;_resizeDelay=10;_appendOnly=!1;_inline=!1;_lazy=!1;_disabled=!1;_loaderDisabled=!1;_columns;_showSpacer=!0;_showLoader=!1;_numToleratedItems;_loading;_autoSize=!1;_trackBy;_options;d_loading=!1;d_numToleratedItems;contentEl;contentTemplate;itemTemplate;loaderTemplate;loaderIconTemplate;templates;_contentTemplate;_itemTemplate;_loaderTemplate;_loaderIconTemplate;first=0;last=0;page=0;isRangeChanged=!1;numItemsInViewport=0;lastScrollPos=0;lazyLoadState={};loaderArr=[];spacerStyle={};contentStyle={};scrollTimeout;resizeTimeout;initialized=!1;windowResizeListener;defaultWidth;defaultHeight;defaultContentWidth;defaultContentHeight;_contentStyleClass;get contentStyleClass(){return this._contentStyleClass}set contentStyleClass(t){this._contentStyleClass=t}get vertical(){return this._orientation==="vertical"}get horizontal(){return this._orientation==="horizontal"}get both(){return this._orientation==="both"}get loadedItems(){return this._items&&!this.d_loading?this.both?this._items.slice(this._appendOnly?0:this.first.rows,this.last.rows).map(t=>this._columns?t:Array.isArray(t)?t.slice(this._appendOnly?0:this.first.cols,this.last.cols):t):this.horizontal&&this._columns?this._items:this._items.slice(this._appendOnly?0:this.first,this.last):[]}get loadedRows(){return this.d_loading?this._loaderDisabled?this.loaderArr:[]:this.loadedItems}get loadedColumns(){return this._columns&&(this.both||this.horizontal)?this.d_loading&&this._loaderDisabled?this.both?this.loaderArr[0]:this.loaderArr:this._columns.slice(this.both?this.first.cols:this.first,this.both?this.last.cols:this.last):this._columns}_componentStyle=d($e);constructor(t){super(),this.zone=t}onInit(){this.setInitialState()}onChanges(t){let i=!1;if(this.scrollHeight=="100%"&&(this.height="100%"),t.loading){let{previousValue:n,currentValue:o}=t.loading;this.lazy&&n!==o&&o!==this.d_loading&&(this.d_loading=o,i=!0)}if(t.orientation&&(this.lastScrollPos=this.both?{top:0,left:0}:0),t.numToleratedItems){let{previousValue:n,currentValue:o}=t.numToleratedItems;n!==o&&o!==this.d_numToleratedItems&&(this.d_numToleratedItems=o)}if(t.options){let{previousValue:n,currentValue:o}=t.options;this.lazy&&n?.loading!==o?.loading&&o?.loading!==this.d_loading&&(this.d_loading=o.loading,i=!0),n?.numToleratedItems!==o?.numToleratedItems&&o?.numToleratedItems!==this.d_numToleratedItems&&(this.d_numToleratedItems=o.numToleratedItems)}this.initialized&&!i&&(t.items?.previousValue?.length!==t.items?.currentValue?.length||t.itemSize||t.scrollHeight||t.scrollWidth)&&this.init()}onAfterContentInit(){this.templates.forEach(t=>{switch(t.getType()){case"content":this._contentTemplate=t.template;break;case"item":this._itemTemplate=t.template;break;case"loader":this._loaderTemplate=t.template;break;case"loadericon":this._loaderIconTemplate=t.template;break;default:this._itemTemplate=t.template;break}})}onAfterViewInit(){Promise.resolve().then(()=>{this.viewInit()})}onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptm("host")),this.initialized||this.viewInit()}onDestroy(){this.unbindResizeListener(),this.contentEl=null,this.initialized=!1}viewInit(){kt(this.platformId)&&!this.initialized&&Zt(this.elementViewChild?.nativeElement)&&(this.setInitialState(),this.setContentEl(this.contentEl),this.init(),this.defaultWidth=mt(this.elementViewChild?.nativeElement),this.defaultHeight=ft(this.elementViewChild?.nativeElement),this.defaultContentWidth=mt(this.contentEl),this.defaultContentHeight=ft(this.contentEl),this.initialized=!0)}init(){this._disabled||(this.bindResizeListener(),setTimeout(()=>{this.setSpacerSize(),this.setSize(),this.calculateOptions(),this.calculateAutoSize(),this.cd.detectChanges()},1))}setContentEl(t){this.contentEl=t||this.contentViewChild?.nativeElement||Ct(this.elementViewChild?.nativeElement,".p-virtualscroller-content")}setInitialState(){this.first=this.both?{rows:0,cols:0}:0,this.last=this.both?{rows:0,cols:0}:0,this.numItemsInViewport=this.both?{rows:0,cols:0}:0,this.lastScrollPos=this.both?{top:0,left:0}:0,(this.d_loading===void 0||this.d_loading===!1)&&(this.d_loading=this._loading||!1),this.d_numToleratedItems=this._numToleratedItems,this.loaderArr=this.loaderArr.length>0?this.loaderArr:[]}getElementRef(){return this.elementViewChild}getPageByFirst(t){return Math.floor(((t??this.first)+this.d_numToleratedItems*4)/(this._step||1))}isPageChanged(t){return this._step?this.page!==this.getPageByFirst(t??this.first):!0}scrollTo(t){this.elementViewChild?.nativeElement?.scrollTo(t)}scrollToIndex(t,i="auto"){if(this.both?t.every(o=>o>-1):t>-1){let o=this.first,{scrollTop:s=0,scrollLeft:l=0}=this.elementViewChild?.nativeElement,{numToleratedItems:y}=this.calculateNumItems(),g=this.getContentPosition(),u=this.itemSize,D=(h=0,b)=>h<=b?0:h,I=(h,b,H)=>h*b+H,j=(h=0,b=0)=>this.scrollTo({left:h,top:b,behavior:i}),k=this.both?{rows:0,cols:0}:0,ct=!1,c=!1;this.both?(k={rows:D(t[0],y[0]),cols:D(t[1],y[1])},j(I(k.cols,u[1],g.left),I(k.rows,u[0],g.top)),c=this.lastScrollPos.top!==s||this.lastScrollPos.left!==l,ct=k.rows!==o.rows||k.cols!==o.cols):(k=D(t,y),this.horizontal?j(I(k,u,g.left),s):j(l,I(k,u,g.top)),c=this.lastScrollPos!==(this.horizontal?l:s),ct=k!==o),this.isRangeChanged=ct,c&&(this.first=k)}}scrollInView(t,i,n="auto"){if(i){let{first:o,viewport:s}=this.getRenderedRange(),l=(u=0,D=0)=>this.scrollTo({left:u,top:D,behavior:n}),y=i==="to-start",g=i==="to-end";if(y){if(this.both)s.first.rows-o.rows>t[0]?l(s.first.cols*this._itemSize[1],(s.first.rows-1)*this._itemSize[0]):s.first.cols-o.cols>t[1]&&l((s.first.cols-1)*this._itemSize[1],s.first.rows*this._itemSize[0]);else if(s.first-o>t){let u=(s.first-1)*this._itemSize;this.horizontal?l(u,0):l(0,u)}}else if(g){if(this.both)s.last.rows-o.rows<=t[0]+1?l(s.first.cols*this._itemSize[1],(s.first.rows+1)*this._itemSize[0]):s.last.cols-o.cols<=t[1]+1&&l((s.first.cols+1)*this._itemSize[1],s.first.rows*this._itemSize[0]);else if(s.last-o<=t+1){let u=(s.first+1)*this._itemSize;this.horizontal?l(u,0):l(0,u)}}}else this.scrollToIndex(t,n)}getRenderedRange(){let t=(o,s)=>s||o?Math.floor(o/(s||o)):0,i=this.first,n=0;if(this.elementViewChild?.nativeElement){let{scrollTop:o,scrollLeft:s}=this.elementViewChild.nativeElement;if(this.both)i={rows:t(o,this._itemSize[0]),cols:t(s,this._itemSize[1])},n={rows:i.rows+this.numItemsInViewport.rows,cols:i.cols+this.numItemsInViewport.cols};else{let l=this.horizontal?s:o;i=t(l,this._itemSize),n=i+this.numItemsInViewport}}return{first:this.first,last:this.last,viewport:{first:i,last:n}}}calculateNumItems(){let t=this.getContentPosition(),i=(this.elementViewChild?.nativeElement?this.elementViewChild.nativeElement.offsetWidth-t.left:0)||0,n=(this.elementViewChild?.nativeElement?this.elementViewChild.nativeElement.offsetHeight-t.top:0)||0,o=(g,u)=>u||g?Math.ceil(g/(u||g)):0,s=g=>Math.ceil(g/2),l=this.both?{rows:o(n,this._itemSize[0]),cols:o(i,this._itemSize[1])}:o(this.horizontal?i:n,this._itemSize),y=this.d_numToleratedItems||(this.both?[s(l.rows),s(l.cols)]:s(l));return{numItemsInViewport:l,numToleratedItems:y}}calculateOptions(){let{numItemsInViewport:t,numToleratedItems:i}=this.calculateNumItems(),n=(l,y,g,u=!1)=>this.getLast(l+y+(l<g?2:3)*g,u),o=this.first,s=this.both?{rows:n(this.first.rows,t.rows,i[0]),cols:n(this.first.cols,t.cols,i[1],!0)}:n(this.first,t,i);this.last=s,this.numItemsInViewport=t,this.d_numToleratedItems=i,this._showLoader&&(this.loaderArr=this.both?Array.from({length:t.rows}).map(()=>Array.from({length:t.cols})):Array.from({length:t})),this._lazy&&Promise.resolve().then(()=>{this.lazyLoadState={first:this._step?this.both?{rows:0,cols:o.cols}:0:o,last:Math.min(this._step?this._step:this.last,this._items.length)},this.handleEvents("onLazyLoad",this.lazyLoadState)})}calculateAutoSize(){this._autoSize&&!this.d_loading&&Promise.resolve().then(()=>{if(this.contentEl){this.contentEl.style.minHeight=this.contentEl.style.minWidth="auto",this.contentEl.style.position="relative",this.elementViewChild.nativeElement.style.contain="none";let[t,i]=[mt(this.contentEl),ft(this.contentEl)];t!==this.defaultContentWidth&&(this.elementViewChild.nativeElement.style.width=""),i!==this.defaultContentHeight&&(this.elementViewChild.nativeElement.style.height="");let[n,o]=[mt(this.elementViewChild.nativeElement),ft(this.elementViewChild.nativeElement)];(this.both||this.horizontal)&&(this.elementViewChild.nativeElement.style.width=n<this.defaultWidth?n+"px":this._scrollWidth||this.defaultWidth+"px"),(this.both||this.vertical)&&(this.elementViewChild.nativeElement.style.height=o<this.defaultHeight?o+"px":this._scrollHeight||this.defaultHeight+"px"),this.contentEl.style.minHeight=this.contentEl.style.minWidth="",this.contentEl.style.position="",this.elementViewChild.nativeElement.style.contain=""}})}getLast(t=0,i=!1){return this._items?Math.min(i?(this._columns||this._items[0]).length:this._items.length,t):0}getContentPosition(){if(this.contentEl){let t=getComputedStyle(this.contentEl),i=parseFloat(t.paddingLeft)+Math.max(parseFloat(t.left)||0,0),n=parseFloat(t.paddingRight)+Math.max(parseFloat(t.right)||0,0),o=parseFloat(t.paddingTop)+Math.max(parseFloat(t.top)||0,0),s=parseFloat(t.paddingBottom)+Math.max(parseFloat(t.bottom)||0,0);return{left:i,right:n,top:o,bottom:s,x:i+n,y:o+s}}return{left:0,right:0,top:0,bottom:0,x:0,y:0}}setSize(){if(this.elementViewChild?.nativeElement){let t=this.elementViewChild.nativeElement,i=t.parentElement?.parentElement,n=t.offsetWidth,o=i?.offsetWidth||0,s=this._scrollWidth||`${n||o}px`,l=t.offsetHeight,y=i?.offsetHeight||0,g=this._scrollHeight||`${l||y}px`,u=(D,I)=>t.style[D]=I;this.both||this.horizontal?(u("height",g),u("width",s)):u("height",g)}}setSpacerSize(){if(this._items){let t=this.getContentPosition(),i=(n,o,s,l=0)=>this.spacerStyle=$t(X({},this.spacerStyle),{[`${n}`]:(o||[]).length*s+l+"px"});this.both?(i("height",this._items,this._itemSize[0],t.y),i("width",this._columns||this._items[1],this._itemSize[1],t.x)):this.horizontal?i("width",this._columns||this._items,this._itemSize,t.x):i("height",this._items,this._itemSize,t.y)}}setContentPosition(t){if(this.contentEl&&!this._appendOnly){let i=t?t.first:this.first,n=(s,l)=>s*l,o=(s=0,l=0)=>this.contentStyle=$t(X({},this.contentStyle),{transform:`translate3d(${s}px, ${l}px, 0)`});if(this.both)o(n(i.cols,this._itemSize[1]),n(i.rows,this._itemSize[0]));else{let s=n(i,this._itemSize);this.horizontal?o(s,0):o(0,s)}}}onScrollPositionChange(t){let i=t.target;if(!i)throw new Error("Event target is null");let n=this.getContentPosition(),o=(c,h)=>c?c>h?c-h:c:0,s=(c,h)=>h||c?Math.floor(c/(h||c)):0,l=(c,h,b,H,Y,dt)=>c<=Y?Y:dt?b-H-Y:h+Y-1,y=(c,h,b,H,Y,dt,Lt)=>c<=dt?0:Math.max(0,Lt?c<h?b:c-dt:c>h?b:c-2*dt),g=(c,h,b,H,Y,dt=!1)=>{let Lt=h+H+2*Y;return c>=Y&&(Lt+=Y+1),this.getLast(Lt,dt)},u=o(i.scrollTop,n.top),D=o(i.scrollLeft,n.left),I=this.both?{rows:0,cols:0}:0,j=this.last,k=!1,ct=this.lastScrollPos;if(this.both){let c=this.lastScrollPos.top<=u,h=this.lastScrollPos.left<=D;if(!this._appendOnly||this._appendOnly&&(c||h)){let b={rows:s(u,this._itemSize[0]),cols:s(D,this._itemSize[1])},H={rows:l(b.rows,this.first.rows,this.last.rows,this.numItemsInViewport.rows,this.d_numToleratedItems[0],c),cols:l(b.cols,this.first.cols,this.last.cols,this.numItemsInViewport.cols,this.d_numToleratedItems[1],h)};I={rows:y(b.rows,H.rows,this.first.rows,this.last.rows,this.numItemsInViewport.rows,this.d_numToleratedItems[0],c),cols:y(b.cols,H.cols,this.first.cols,this.last.cols,this.numItemsInViewport.cols,this.d_numToleratedItems[1],h)},j={rows:g(b.rows,I.rows,this.last.rows,this.numItemsInViewport.rows,this.d_numToleratedItems[0]),cols:g(b.cols,I.cols,this.last.cols,this.numItemsInViewport.cols,this.d_numToleratedItems[1],!0)},k=I.rows!==this.first.rows||j.rows!==this.last.rows||I.cols!==this.first.cols||j.cols!==this.last.cols||this.isRangeChanged,ct={top:u,left:D}}}else{let c=this.horizontal?D:u,h=this.lastScrollPos<=c;if(!this._appendOnly||this._appendOnly&&h){let b=s(c,this._itemSize),H=l(b,this.first,this.last,this.numItemsInViewport,this.d_numToleratedItems,h);I=y(b,H,this.first,this.last,this.numItemsInViewport,this.d_numToleratedItems,h),j=g(b,I,this.last,this.numItemsInViewport,this.d_numToleratedItems),k=I!==this.first||j!==this.last||this.isRangeChanged,ct=c}}return{first:I,last:j,isRangeChanged:k,scrollPos:ct}}onScrollChange(t){let{first:i,last:n,isRangeChanged:o,scrollPos:s}=this.onScrollPositionChange(t);if(o){let l={first:i,last:n};if(this.setContentPosition(l),this.first=i,this.last=n,this.lastScrollPos=s,this.handleEvents("onScrollIndexChange",l),this._lazy&&this.isPageChanged(i)){let y={first:this._step?Math.min(this.getPageByFirst(i)*this._step,this._items.length-this._step):i,last:Math.min(this._step?(this.getPageByFirst(i)+1)*this._step:n,this._items.length)};(this.lazyLoadState.first!==y.first||this.lazyLoadState.last!==y.last)&&this.handleEvents("onLazyLoad",y),this.lazyLoadState=y}}}onContainerScroll(t){if(this.handleEvents("onScroll",{originalEvent:t}),this._delay){if(this.scrollTimeout&&clearTimeout(this.scrollTimeout),!this.d_loading&&this._showLoader){let{isRangeChanged:i}=this.onScrollPositionChange(t);(i||this._step&&this.isPageChanged())&&(this.d_loading=!0,this.cd.detectChanges())}this.scrollTimeout=setTimeout(()=>{this.onScrollChange(t),this.d_loading&&this._showLoader&&(!this._lazy||this._loading===void 0)&&(this.d_loading=!1,this.page=this.getPageByFirst()),this.cd.detectChanges()},this._delay)}else!this.d_loading&&this.onScrollChange(t)}bindResizeListener(){kt(this.platformId)&&(this.windowResizeListener||this.zone.runOutsideAngular(()=>{let t=this.document.defaultView,i=ge()?"orientationchange":"resize";this.windowResizeListener=this.renderer.listen(t,i,this.onWindowResize.bind(this))}))}unbindResizeListener(){this.windowResizeListener&&(this.windowResizeListener(),this.windowResizeListener=null)}onWindowResize(){this.resizeTimeout&&clearTimeout(this.resizeTimeout),this.resizeTimeout=setTimeout(()=>{if(Zt(this.elementViewChild?.nativeElement)){let[t,i]=[mt(this.elementViewChild?.nativeElement),ft(this.elementViewChild?.nativeElement)],[n,o]=[t!==this.defaultWidth,i!==this.defaultHeight];(this.both?n||o:this.horizontal?n:this.vertical&&o)&&this.zone.run(()=>{this.d_numToleratedItems=this._numToleratedItems,this.defaultWidth=t,this.defaultHeight=i,this.defaultContentWidth=mt(this.contentEl),this.defaultContentHeight=ft(this.contentEl),this.init()})}},this._resizeDelay)}handleEvents(t,i){return this.options&&this.options[t]?this.options[t](i):this[t].emit(i)}getContentOptions(){return{contentStyleClass:`p-virtualscroller-content ${this.d_loading?"p-virtualscroller-loading":""}`,items:this.loadedItems,getItemOptions:t=>this.getOptions(t),loading:this.d_loading,getLoaderOptions:(t,i)=>this.getLoaderOptions(t,i),itemSize:this._itemSize,rows:this.loadedRows,columns:this.loadedColumns,spacerStyle:this.spacerStyle,contentStyle:this.contentStyle,vertical:this.vertical,horizontal:this.horizontal,both:this.both,scrollTo:this.scrollTo.bind(this),scrollToIndex:this.scrollToIndex.bind(this),orientation:this._orientation,scrollableElement:this.elementViewChild?.nativeElement}}getOptions(t){let i=(this._items||[]).length,n=this.both?this.first.rows+t:this.first+t;return{index:n,count:i,first:n===0,last:n===i-1,even:n%2===0,odd:n%2!==0}}getLoaderOptions(t,i){let n=this.loaderArr.length;return X({index:t,count:n,first:t===0,last:t===n-1,even:t%2===0,odd:t%2!==0,loading:this.d_loading},i)}static \u0275fac=function(i){return new(i||e)(Tt(zt))};static \u0275cmp=S({type:e,selectors:[["p-scroller"],["p-virtualscroller"],["p-virtual-scroller"],["p-virtualScroller"]],contentQueries:function(i,n,o){if(i&1&&Dt(o,We,4)(o,vi,4)(o,_i,4)(o,yi,4)(o,Ht,4),i&2){let s;M(s=V())&&(n.contentTemplate=s.first),M(s=V())&&(n.itemTemplate=s.first),M(s=V())&&(n.loaderTemplate=s.first),M(s=V())&&(n.loaderIconTemplate=s.first),M(s=V())&&(n.templates=s)}},viewQuery:function(i,n){if(i&1&&Ot(xi,5)(We,5),i&2){let o;M(o=V())&&(n.elementViewChild=o.first),M(o=V())&&(n.contentViewChild=o.first)}},hostVars:2,hostBindings:function(i,n){i&2&&ie("height",n.height)},inputs:{hostName:"hostName",id:"id",style:"style",styleClass:"styleClass",tabindex:"tabindex",items:"items",itemSize:"itemSize",scrollHeight:"scrollHeight",scrollWidth:"scrollWidth",orientation:"orientation",step:"step",delay:"delay",resizeDelay:"resizeDelay",appendOnly:"appendOnly",inline:"inline",lazy:"lazy",disabled:"disabled",loaderDisabled:"loaderDisabled",columns:"columns",showSpacer:"showSpacer",showLoader:"showLoader",numToleratedItems:"numToleratedItems",loading:"loading",autoSize:"autoSize",trackBy:"trackBy",options:"options"},outputs:{onLazyLoad:"onLazyLoad",onScroll:"onScroll",onScrollIndexChange:"onScrollIndexChange"},features:[F([$e,{provide:Ue,useExisting:e},{provide:N,useExisting:e}]),U([v]),m],ngContentSelectors:Ci,decls:3,vars:2,consts:[["disabledContainer",""],["element",""],["buildInContent",""],["content",""],["buildInLoader",""],["buildInLoaderIcon",""],[4,"ngIf","ngIfElse"],[3,"scroll","ngStyle","pBind"],[3,"class","ngStyle","pBind",4,"ngIf"],[3,"class","pBind",4,"ngIf"],[4,"ngTemplateOutlet","ngTemplateOutletContext"],[3,"pBind"],[4,"ngFor","ngForOf","ngForTrackBy"],[3,"ngStyle","pBind"],[4,"ngFor","ngForOf"],["data-p-icon","spinner",3,"spin","pBind"],[4,"ngIf"]],template:function(i,n){if(i&1&&(yt(),T(0,Ai,8,10,"ng-container",6)(1,Wi,2,1,"ng-template",null,0,St)),i&2){let o=wt(2);a("ngIf",!n._disabled)("ngIfElse",o)}},dependencies:[rt,re,Ft,Bt,le,_e,Z,v],encapsulation:2})}return e})(),ks=(()=>{class e{static \u0275fac=function(i){return new(i||e)};static \u0275mod=$({type:e});static \u0275inj=W({imports:[Qi,Z,Z]})}return e})();export{Un as a,Zn as b,Kn as c,Ie as d,jt as e,Tn as f,wn as g,Oe as h,Ne as i,zo as j,Qo as k,rs as l,Qi as m,ks as n,An as o,Rn as p};
