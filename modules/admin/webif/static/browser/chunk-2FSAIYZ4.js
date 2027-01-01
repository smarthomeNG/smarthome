import{g as Ae}from"./chunk-BBRJXXPH.js";import{a as Be,b as Ne,e as Fe}from"./chunk-WPX5WWQA.js";import{b as Re,e as Le}from"./chunk-OUBGROKM.js";import{E as Me,G as Ve,e as ve}from"./chunk-C7TBLGUC.js";import{La as Se,Ma as F,O as _e,P as ye,Pa as Ie,Ra as we,Ta as w,Ua as Ee,Va as Te,hb as De,j as fe,l as ge,n as xe,q as ke,z as Ce}from"./chunk-DZRFJ5D5.js";import{$b as ne,Ac as pe,Bb as K,Cb as W,Db as X,Fb as Z,Gb as J,Gc as he,Hb as a,Hc as ue,I as u,Ib as l,Jb as d,Jc as H,Kb as D,Nb as ee,Ob as L,Pb as P,Pc as S,Rb as U,Tc as k,Vb as M,W as j,X as E,Xb as p,Xc as be,Y as $,Ya as s,_ as q,_b as te,aa as m,ac as V,ad as I,bc as N,bd as me,ga as R,ha as A,ia as C,ic as ie,jc as x,kb as v,kc as y,lb as G,lc as z,mc as oe,na as T,nc as re,ob as Y,p as h,pb as B,qb as f,qc as ce,ra as Q,rc as ae,sc as se,uc as le,v as b,wa as _,wc as de,yb as g}from"./chunk-6ZTRSOEU.js";var Pe=class n{constructor(){this.http=m(ve);this.appConfig=m(Me);this.log=m(Ve)}CheckEvalData(o){let i=this.appConfig.apiUrl+"services/evalcheck/";return this.http.put(i,o).pipe(b(t=>{let r=t;if(r)return r;this.log.log("ServicesApiService.CheckEvalData","fail: undefined result")}),u(t=>(this.log.error("ServicesApiService.CheckEvalData: Could not set plugin config data - "+t.error.error),h({}))))}CheckYamlText(o){let i=this.appConfig.apiUrl+"services/yamlcheck/";return this.http.put(i,o,{responseType:"text"}).pipe(b(t=>{let r=t;return r||(this.log.log("ServicesApiService.CheckYamlText","fail: undefined result"),"")}),u(t=>(this.log.error("ServicesApiService.CheckYamlText: Could not set plugin config data - "+t.error.error),h({}))))}ConvertToYamlText(o){let i=this.appConfig.apiUrl+"services/yamlconvert/";return this.http.put(i,o,{responseType:"text"}).pipe(b(t=>{let r=t;if(r)return r;this.log.log("ServicesApiService.ConvertToYamlText","fail: undefined result")}),u(t=>(this.log.error("ServicesApiService.ConvertToYamlText: Could not set plugin config data - "+t.error.error),h({}))))}getCacheOrphans(){let e=this.appConfig.apiUrl+"services/cachecheck/";return this.http.get(e).pipe(u(i=>(this.log.error("ServicesApiService (getCacheOrphans): Could not read cache orphans data - "+i.error.error),h({}))))}deleteCacheFile(o){let i=this.appConfig.apiUrl+"services/cachefile_delete?filename="+encodeURIComponent(o);return this.http.put(i,"xxx").pipe(b(t=>{let r=t;if(r)return r;this.log.log("ServicesApiService.deleteCacheFile","fail: undefined result")}),u(t=>(this.log.error("ServicesApiService.deleteCacheFile: Could not set plugin config data - "+t.error.error),h({}))))}hashPassword(o){let e=this.appConfig.apiUrl+"services/hashpassword/";return this.http.put(e,o).pipe(b(i=>i?.hash??null),u(i=>(this.log.error("ServicesApiService.hashPassword: Could not create password hash - "+i.message),h(null))))}checkPassword(o,e){let i=this.appConfig.apiUrl+"services/checkpassword/";return this.http.put(i,{password:o,hash:e}).pipe(b(t=>t?.match===!0),u(t=>(this.log.error("ServicesApiService.checkPassword: Could not check password - "+t.message),h(!1))))}generateSecret(){let o=this.appConfig.apiUrl+"services/generatesecret/";return this.http.put(o,null).pipe(b(e=>e?.secret??null),u(e=>(this.log.error("ServicesApiService.generateSecret: Could not create secret - "+e.message),h(null))))}static{this.\u0275fac=function(e){return new(e||n)}}static{this.\u0275prov=E({token:n,factory:n.\u0275fac,providedIn:"root"})}};var qe=["data-p-icon","minus"],Ue=(()=>{class n extends Te{static \u0275fac=(()=>{let e;return function(t){return(e||(e=_(n)))(t||n)}})();static \u0275cmp=v({type:n,selectors:[["","data-p-icon","minus"]],features:[B],attrs:qe,decls:1,vars:0,consts:[["d","M13.2222 7.77778H0.777778C0.571498 7.77778 0.373667 7.69584 0.227806 7.54998C0.0819442 7.40412 0 7.20629 0 7.00001C0 6.79373 0.0819442 6.5959 0.227806 6.45003C0.373667 6.30417 0.571498 6.22223 0.777778 6.22223H13.2222C13.4285 6.22223 13.6263 6.30417 13.7722 6.45003C13.9181 6.5959 14 6.79373 14 7.00001C14 7.20629 13.9181 7.40412 13.7722 7.54998C13.6263 7.69584 13.4285 7.77778 13.2222 7.77778Z","fill","currentColor"]],template:function(i,t){i&1&&(C(),ee(0,"path",0))},encapsulation:2})}return n})();function Qe(n,o){if(n&1&&(l(0,"span",4),y(1),d()),n&2){let e=o.ariaLabelledBy,i=p();a("id",e),s(),z(i.title())}}function Ge(n,o){if(n&1&&(l(0,"pre"),y(1),d()),n&2){let e=p();s(),re("",e.text(),`

`,o)}}function Ye(n,o){if(n&1&&(l(0,"li"),y(1),d()),n&2){let e=o.$implicit;s(),z(e)}}function Ke(n,o){if(n&1&&(y(0),l(1,"ul"),Z(2,Ye,2,1,"li",null,X),d()),n&2){let e=p();oe(" ",e.text()," "),s(2),J(e.list())}}function We(n,o){if(n&1){let e=U();l(0,"button",5),he(1,"translate"),M("click",function(){R(e);let t=p();return A(t.visible.set(!1))}),d()}n&2&&a("label",le(ue(1,2,"BUTTON.CLOSE")))}var ze=class n{constructor(){this.visible=be.required();this.title=k.required();this.text=k("");this.errors=k.required();this.report=S(()=>{let o=this.errors();return typeof o=="string"?o:""});this.list=S(()=>{let o=this.errors();return typeof o=="string"?[]:o})}static{this.\u0275fac=function(e){return new(e||n)}}static{this.\u0275cmp=v({type:n,selectors:[["app-error-list-dialog"]],inputs:{visible:[1,"visible"],title:[1,"title"],text:[1,"text"],errors:[1,"errors"]},outputs:{visible:"visibleChange"},decls:8,vars:4,consts:[["header",""],["footer",""],[3,"visibleChange","visible","modal","blockScroll"],[1,"shng-dialog-body"],[3,"id"],["pButton","","type","button","severity","secondary","icon","fa fa-times",3,"click","label"]],template:function(e,i){if(e&1){let t=U();l(0,"p-dialog",2),se("visibleChange",function(c){return R(t),ae(i.visible,c)||(i.visible=c),A(c)}),f(1,Qe,2,2,"ng-template",null,0,H),l(3,"div",3),K(4,Ge,2,2,"pre")(5,Ke,4,1),d(),f(6,We,2,4,"ng-template",null,1,H),d()}if(e&2){let t;ce("visible",i.visible),a("modal",!0)("blockScroll",!0),s(4),W((t=i.report())?4:5,t)}},dependencies:[De,Re,Le,Ce],encapsulation:2,changeDetection:0})}};var He=`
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
`;var Xe=["icon"],Ze=["input"],Je=(n,o,e)=>({checked:n,class:o,dataP:e});function et(n,o){if(n&1&&D(0,"span",8),n&2){let e=p(3);x(e.cx("icon")),a("ngClass",e.checkboxIcon)("pBind",e.ptm("icon")),g("data-p",e.dataP)}}function tt(n,o){if(n&1&&(C(),D(0,"svg",9)),n&2){let e=p(3);x(e.cx("icon")),a("pBind",e.ptm("icon")),g("data-p",e.dataP)}}function nt(n,o){if(n&1&&(L(0),f(1,et,1,5,"span",6)(2,tt,1,4,"svg",7),P()),n&2){let e=p(2);s(),a("ngIf",e.checkboxIcon),s(),a("ngIf",!e.checkboxIcon)}}function it(n,o){if(n&1&&(C(),D(0,"svg",10)),n&2){let e=p(2);x(e.cx("icon")),a("pBind",e.ptm("icon")),g("data-p",e.dataP)}}function ot(n,o){if(n&1&&(L(0),f(1,nt,3,2,"ng-container",3)(2,it,1,4,"svg",5),P()),n&2){let e=p();s(),a("ngIf",e.checked),s(),a("ngIf",e._indeterminate())}}function rt(n,o){}function ct(n,o){n&1&&f(0,rt,0,0,"ng-template")}var at=`
    ${He}

    /* For PrimeNG */
    p-checkBox.ng-invalid.ng-dirty .p-checkbox-box,
    p-check-box.ng-invalid.ng-dirty .p-checkbox-box,
    p-checkbox.ng-invalid.ng-dirty .p-checkbox-box {
        border-color: dt('checkbox.invalid.border.color');
    }
`,st={root:({instance:n})=>["p-checkbox p-component",{"p-checkbox-checked p-highlight":n.checked,"p-disabled":n.$disabled(),"p-invalid":n.invalid(),"p-variant-filled":n.$variant()==="filled","p-checkbox-sm p-inputfield-sm":n.size()==="small","p-checkbox-lg p-inputfield-lg":n.size()==="large"}],box:"p-checkbox-box",input:"p-checkbox-input",icon:"p-checkbox-icon"},Oe=(()=>{class n extends Ie{name="checkbox";style=at;classes=st;static \u0275fac=(()=>{let e;return function(t){return(e||(e=_(n)))(t||n)}})();static \u0275prov=E({token:n,factory:n.\u0275fac})}return n})();var je=new q("CHECKBOX_INSTANCE"),lt={provide:Ne,useExisting:j(()=>$e),multi:!0},$e=(()=>{class n extends Ae{componentName="Checkbox";hostName="";value;binary;ariaLabelledBy;ariaLabel;tabindex;inputId;inputStyle;styleClass;inputClass;indeterminate=!1;formControl;checkboxIcon;readonly;autofocus;trueValue=!0;falseValue=!1;variant=k();size=k();onChange=new T;onFocus=new T;onBlur=new T;inputViewChild;get checked(){return this._indeterminate()?!1:this.binary?this.modelValue()===this.trueValue:ye(this.value,this.modelValue())}_indeterminate=Q(void 0);checkboxIconTemplate;templates;_checkboxIconTemplate;focused=!1;_componentStyle=m(Oe);bindDirectiveInstance=m(w,{self:!0});$pcCheckbox=m(je,{optional:!0,skipSelf:!0})??void 0;$variant=S(()=>this.variant()||this.config.inputStyle()||this.config.inputVariant());onAfterContentInit(){this.templates?.forEach(e=>{switch(e.getType()){case"icon":this._checkboxIconTemplate=e.template;break;case"checkboxicon":this._checkboxIconTemplate=e.template;break}})}onChanges(e){e.indeterminate&&this._indeterminate.set(e.indeterminate.currentValue)}onAfterViewChecked(){this.bindDirectiveInstance.setAttrs(this.ptms(["host","root"]))}updateModel(e){let i,t=this.injector.get(Fe,null,{optional:!0,self:!0}),r=t&&!this.formControl?t.value:this.modelValue();this.binary?(i=this._indeterminate()?this.trueValue:this.checked?this.falseValue:this.trueValue,this.writeModelValue(i),this.onModelChange(i)):(this.checked||this._indeterminate()?i=r.filter(c=>!_e(c,this.value)):i=r?[...r,this.value]:[this.value],this.onModelChange(i),this.writeModelValue(i),this.formControl&&this.formControl.setValue(i)),this._indeterminate()&&this._indeterminate.set(!1),this.onChange.emit({checked:i,originalEvent:e})}handleChange(e){this.readonly||this.updateModel(e)}onInputFocus(e){this.focused=!0,this.onFocus.emit(e)}onInputBlur(e){this.focused=!1,this.onBlur.emit(e),this.onModelTouched()}focus(){this.inputViewChild?.nativeElement.focus()}writeControlValue(e,i){i(e),this.cd.markForCheck()}get dataP(){return this.cn({invalid:this.invalid(),checked:this.checked,disabled:this.$disabled(),filled:this.$variant()==="filled",[this.size()]:this.size()})}static \u0275fac=(()=>{let e;return function(t){return(e||(e=_(n)))(t||n)}})();static \u0275cmp=v({type:n,selectors:[["p-checkbox"],["p-checkBox"],["p-check-box"]],contentQueries:function(i,t,r){if(i&1&&te(r,Xe,4)(r,Se,4),i&2){let c;V(c=N())&&(t.checkboxIconTemplate=c.first),V(c=N())&&(t.templates=c)}},viewQuery:function(i,t){if(i&1&&ne(Ze,5),i&2){let r;V(r=N())&&(t.inputViewChild=r.first)}},hostVars:6,hostBindings:function(i,t){i&2&&(g("data-p-highlight",t.checked)("data-p-checked",t.checked)("data-p-disabled",t.$disabled())("data-p",t.dataP),x(t.cn(t.cx("root"),t.styleClass)))},inputs:{hostName:"hostName",value:"value",binary:[2,"binary","binary",I],ariaLabelledBy:"ariaLabelledBy",ariaLabel:"ariaLabel",tabindex:[2,"tabindex","tabindex",me],inputId:"inputId",inputStyle:"inputStyle",styleClass:"styleClass",inputClass:"inputClass",indeterminate:[2,"indeterminate","indeterminate",I],formControl:"formControl",checkboxIcon:"checkboxIcon",readonly:[2,"readonly","readonly",I],autofocus:[2,"autofocus","autofocus",I],trueValue:"trueValue",falseValue:"falseValue",variant:[1,"variant"],size:[1,"size"]},outputs:{onChange:"onChange",onFocus:"onFocus",onBlur:"onBlur"},features:[de([lt,Oe,{provide:je,useExisting:n},{provide:we,useExisting:n}]),Y([w]),B],decls:5,vars:26,consts:[["input",""],["type","checkbox",3,"focus","blur","change","checked","pBind"],[3,"pBind"],[4,"ngIf"],[4,"ngTemplateOutlet","ngTemplateOutletContext"],["data-p-icon","minus",3,"class","pBind",4,"ngIf"],[3,"class","ngClass","pBind",4,"ngIf"],["data-p-icon","check",3,"class","pBind",4,"ngIf"],[3,"ngClass","pBind"],["data-p-icon","check",3,"pBind"],["data-p-icon","minus",3,"pBind"]],template:function(i,t){i&1&&(l(0,"input",1,0),M("focus",function(c){return t.onInputFocus(c)})("blur",function(c){return t.onInputBlur(c)})("change",function(c){return t.handleChange(c)}),d(),l(2,"div",2),f(3,ot,3,2,"ng-container",3)(4,ct,1,0,null,4),d()),i&2&&(ie(t.inputStyle),x(t.cn(t.cx("input"),t.inputClass)),a("checked",t.checked)("pBind",t.ptm("input")),g("id",t.inputId)("value",t.value)("name",t.name())("tabindex",t.tabindex)("required",t.required()?"":void 0)("readonly",t.readonly?"":void 0)("disabled",t.$disabled()?"":void 0)("aria-labelledby",t.ariaLabelledBy)("aria-label",t.ariaLabel),s(2),x(t.cx("box")),a("pBind",t.ptm("box")),g("data-p",t.dataP),s(),a("ngIf",!t.checkboxIconTemplate&&!t._checkboxIconTemplate),s(),a("ngTemplateOutlet",t.checkboxIconTemplate||t._checkboxIconTemplate)("ngTemplateOutletContext",pe(22,Je,t.checked,t.cx("icon"),t.dataP)))},dependencies:[ke,fe,ge,xe,F,Be,Ue,Ee,w],encapsulation:2,changeDetection:0})}return n})(),nn=(()=>{class n{static \u0275fac=function(i){return new(i||n)};static \u0275mod=G({type:n});static \u0275inj=$({imports:[$e,F,F]})}return n})();export{Pe as a,$e as b,nn as c,ze as d};
