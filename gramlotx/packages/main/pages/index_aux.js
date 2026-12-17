import {
    chatRender, chatSend, chatDraftKey, chatCompleted, chatReset, chatResize,
    chatRenderAttachments
} from '@gramlot/gramlot';

export class Logic {
    chatRender(node, params) { return chatRender(this.page,node,params); }
    chatSend(node) { return chatSend(this.page,node); }
    chatDraftKey(node,event) { return chatDraftKey(this.page,node,event); }
    chatCompleted(node,params) { return chatCompleted(this.page,node,params); }
    chatReset(node) { return chatReset(this.page,node); }
    chatResize(node) { return chatResize(this.page,node); }
    chatRenderAttachments(node,params) { return chatRenderAttachments(this.page,node,params); }
}
