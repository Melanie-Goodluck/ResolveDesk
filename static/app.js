'use strict';
const $ = id => document.getElementById(id);
let lastPlaced=null, supportOrder=null, placing=false;
const state = {token:null,user:null,products:[],offset:0,pageSize:10,total:0,hasMore:false,version:0,expiry:null};
const money = (pence,currency='GBP') => new Intl.NumberFormat('en-GB',{style:'currency',currency}).format(pence/100);
const words = value => value.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
function element(tag,text,className){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(className)el.className=className;return el;}
function message(text){$('notice').textContent=text;$('notice').hidden=!text;}
function clearPrivate(){
 sessionStorage.removeItem('resolvedesk.cart');
 $('cart-items').replaceChildren();$('cart-layout').hidden=true;
 $('cart-count').textContent='0';lastPlaced=null;supportOrder=null;
 $('placed').hidden=true;$('ask-order').onclick=null;
 ResolveDeskAuth.clear();requestHistory.reset();refundRequest.reset();supportChat.reset();state.version++;state.token=null;state.user=null;state.offset=0;clearTimeout(state.expiry);$('order-list').replaceChildren();$('item-list').replaceChildren();$('detail-content').hidden=true;$('orders-status').textContent='';$('detail-title').textContent='Your order';$('detail-badge').replaceChildren();$('account-label').textContent='';$('account-button').textContent='Sign in ';}
function navigate(hash){if(location.hash===hash)route();else location.hash=hash;}
function expire(){clearPrivate();message('Your session has ended. Please sign in again.');navigate('#login');}
async function api(path,{method='GET',body,privateRequest=false}={}){
 const token=state.token;const headers={Accept:'application/json'};
 if(body!==undefined)headers['Content-Type']='application/json';
 if(privateRequest){if(!token)throw new Error('Please sign in.');headers.Authorization='Bearer '+token;}
 let response;try{response=await fetch(path,{method,headers,body:body===undefined?undefined:JSON.stringify(body),cache:'no-store',credentials:'omit'});}catch{throw new Error('Cannot reach ResolveDesk. Check that the Python server is running, then try again.');}
 if(privateRequest&&token!==state.token)throw new Error('Session changed.');
 let data;try{data=await response.json();}catch{throw new Error('The server returned an unexpected response. Please try again.');}
 if(!response.ok){if(privateRequest&&response.status===401){expire();throw new Error('Please sign in again.');}throw new Error(typeof data.detail==='string'?data.detail:'Please check the information you entered.');}return data;
}
function illustration(id,name){const img=document.createElement('img');img.src=/^PRD-(00[1-9]|01[0-2])$/.test(id)?`/static/products/${id}-ai.png`:'/static/products/generic.svg';img.alt=name+' — AI-generated image of a fictional demo product';img.loading='lazy';return img;}
function badge(order){return element('span',order.delivery_status==='delayed'?'Delivery delayed':words(order.order_status),'badge '+(order.delivery_status==='delayed'?'delayed':order.order_status==='cancelled'?'cancelled':'shipped'));}
function renderProducts(){const query=$('search').value.trim().toLowerCase(),category=$('category').value;const filtered=state.products.filter(p=>(!category||p.category===category)&&`${p.name} ${p.description}`.toLowerCase().includes(query));$('product-grid').replaceChildren();$('product-count').textContent=`${filtered.length} essential${filtered.length===1?'':'s'}`;$('catalogue-status').textContent=filtered.length?'':'No products match your search.';
 for(const p of filtered){const card=element('article',undefined,'product-card'),art=element('div',undefined,'product-art');art.append(illustration(p.product_id,p.name),element('span',p.product_id.replace('PRD-',''),'number'));const meta=element('div',undefined,'product-meta'),title=element('div',undefined,'product-title');const heading=element('h3'),nameLink=element('a',p.name);nameLink.href='#product/'+p.product_id;heading.append(nameLink);title.append(heading,element('span',money(p.price_pence,p.currency),'price'));meta.append(element('p',p.category,'category'),title,element('p',p.description));const link=element('a','View product','button secondary');link.href='#product/'+p.product_id;const imageLink=element('a');imageLink.href=link.href;imageLink.setAttribute('aria-label','View '+p.name);imageLink.append(art);meta.append(link,cartButton(p));card.append(imageLink,meta);$('product-grid').append(card);}}
async function loadProducts(){const version=state.version;$('catalogue-status').textContent='Loading the collection…';$('retry-products').hidden=true;try{const data=await api('/api/products');state.products=data.products;const selected=$('category').value;$('category').replaceChildren(new Option('All categories',''));for(const category of [...new Set(state.products.map(p=>p.category))])$('category').append(new Option(category,category));$('category').value=selected;renderProducts();}catch(e){if(version===state.version){$('catalogue-status').textContent=e.message;$('retry-products').hidden=false;}}}
function setPagination(){const end=Math.min(state.offset+state.pageSize,state.total);$('page-label').textContent=state.total?`${state.offset+1}–${end} of ${state.total}`:'No orders';$('previous-page').disabled=state.offset===0;$('next-page').disabled=!state.hasMore;}
async function loadOrders(){const version=state.version;$('order-list').replaceChildren();$('orders-status').textContent='Loading your orders…';$('previous-page').disabled=$('next-page').disabled=true;$('page-label').textContent='';try{const data=await api(`/api/orders?newest=true&limit=${state.pageSize}&offset=${state.offset}`,{privateRequest:true});if(version!==state.version)return;state.total=data.total;state.hasMore=data.has_more;setPagination();$('orders-status').textContent=data.total?'': 'You do not have any orders yet.';
 for(const order of data.orders){const card=element('article',undefined,'order-card'),left=element('div'),right=element('div',undefined,'right');left.append(element('h3',order.products.join(' · ') || 'Order'),element('p',order.order_id,'small muted'),badge(order),element('p',order.delivery_note));const link=element('a','View details ','button secondary');link.href='#order/'+order.order_id;right.append(element('p',money(order.total_pence,order.currency)),link);if(order.refunded_pence>0)left.append(element('p',`Recorded refund: ${money(order.refunded_pence,order.currency)}`));card.append(left,right);$('order-list').append(card);}
 }catch(e){if(version===state.version)$('orders-status').textContent=e.message;}}
async function loadDetail(id){const version=state.version;$('detail-title').textContent=id;$('detail-status').textContent='Loading order details…';$('detail-content').hidden=true;$('retry-detail').hidden=true;$('detail-badge').replaceChildren();$('item-list').replaceChildren();try{const [details,purchase]=await Promise.all([api('/api/orders/'+id,{privateRequest:true}),api('/api/orders/'+id+'/items',{privateRequest:true})]);if(version!==state.version)return;const order=details.order;
 const names=purchase.items.map(item=>item.product_name).join(' · ');
 $('detail-title').textContent=names+' ('+id+')';
 $('placed').hidden=lastPlaced!==id;
 $('ask-order').onclick=()=>{supportOrder={id,names};navigate('#support');};
 $('detail-badge').append(badge(order));$('delivery-status').textContent=words(order.delivery_status);$('delivery-note').textContent=order.delivery_note;$('delivery-estimate').textContent=order.estimated_delivery_date?'Recorded delivery estimate: '+new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(order.estimated_delivery_date+'T00:00:00Z')):'No delivery estimate recorded.';$('order-total').textContent=money(order.total_pence,order.currency);$('order-refunded').textContent=money(order.refunded_pence,order.currency);
 for(const item of purchase.items){const row=element('div',undefined,'item'),text=element('div');text.append(element('h3',item.product_name),element('p',`Quantity ${item.quantity} · ${money(item.unit_price_pence,purchase.currency)} each`));row.append(illustration(item.product_id,item.product_name),text,element('span',money(item.line_total_pence,purchase.currency),'price'));$('item-list').append(row);}$('detail-status').textContent='';$('detail-content').hidden=false;
 }catch(e){if(version===state.version){$('detail-status').textContent=e.message;$('retry-detail').hidden=false;}}}
function route(){requestHistory.reset();refundRequest.reset();state.version++;let page=location.hash.slice(1)||'catalogue';if((page==='orders'||page==='requests'||page==='support'||page.startsWith('order/'))&&!state.token)page='login';if(page==='login'&&state.token)page='orders';const productMatch=/^product\/(PRD-[0-9]{3})$/.exec(page);const match=/^order\/(RD-[0-9]{4})$/.exec(page);let view=productMatch?'product':match?'detail':(['catalogue','cart','login','orders','support','requests'].includes(page)?page:'catalogue');for(const name of ['catalogue','cart','login','orders','detail','support','requests','product'])$(name+'-view').hidden=name!==view;$('catalogue-nav').classList.toggle('active',view==='catalogue'||view==='product');$('orders-nav').classList.toggle('active',view==='orders'||view==='detail');$('support-nav').classList.toggle('active',view==='support');$('refund-view').hidden=view!=='support';if(view==='catalogue'&&!state.products.length)loadProducts();$('requests-nav').classList.toggle('active',view==='requests');if(view==='requests')requestHistory.refresh();$('cart-nav').classList.toggle('active',view==='cart');
 updateCartCount();
 if(view==='cart')showCart();
 if(view==='support' && supportOrder){
   $('refund-order').value=supportOrder.id;
   $('support-question').value='Where is my '+supportOrder.names+' (order '+supportOrder.id+')?';
   supportOrder=null;
 }
 if(view==='orders')loadOrders();if(view==='detail')loadDetail(match[1]);if(view==='product')loadProduct(productMatch[1]);}
$('login-form').addEventListener('submit',async event=>{event.preventDefault();$('login-error').textContent='';$('login-submit').disabled=true;const username=$('username').value.trim(),password=$('password').value;try{const data=await api('/api/auth/login',{method:'POST',body:{username,password}});state.token=data.access_token;state.user=data.user;if(data.user.role!=='customer'){ResolveDeskAuth.save(data);location.replace('/staff');return;}ResolveDeskAuth.save(data);state.expiry=setTimeout(expire,data.expires_in*1000);$('account-label').textContent=data.user.username;$('account-button').textContent='Sign out';$('password').value='';message('');claimCart();navigate(['#cart','#support','#requests'].includes(location.hash)?location.hash:'#orders');}catch(e){$('login-error').textContent=e.message;}finally{$('password').value='';$('login-submit').disabled=false;}});
$('account-button').addEventListener('click',async()=>{if(!state.token){message('');location.hash='#login';return;}$('account-button').disabled=true;try{await api('/api/auth/logout',{method:'POST',privateRequest:true});clearPrivate();message('You have signed out.');navigate('#catalogue');}catch(e){message(state.token?'Sign-out could not be confirmed. Please try again. '+e.message:e.message);}finally{$('account-button').disabled=false;}});
const supportChat = ResolveDeskSupport.createSupportController({
  getToken: () => state.token,
  request: question => api('/api/support/investigate', {method:'POST', body:{question}, privateRequest:true}),
  view: {
    reset() {
      $('support-messages').replaceChildren();
      $('support-question').value = '';
      $('support-empty').hidden = false;
    },
    pending(busy) {
      $('support-send').disabled = busy;
      $('support-question').disabled = busy;
      $('clear-support').disabled = busy;
      $('support-send').textContent = busy ? 'Checking…' : 'Send question ';
      $('support-status').textContent = busy ? 'Checking your question…' : '';
    },
    error(text) {
      $('support-error').textContent = text;
      $('support-error').hidden = !text;
    },
    append(role, text) {
      $('support-empty').hidden = true;
      const row = element('article', undefined, 'chat-message ' + role);
      row.append(element('p', role === 'customer' ? 'You' : 'ResolveDesk assistant', 'message-author'), element('p', text, 'message-text'));
      const log = $('support-messages');
      log.append(row);
      // Bound retained display history; the API receives only the current question.
      while (log.children.length > 20) log.firstElementChild.remove();
      log.scrollTop = log.scrollHeight;
    },
    success() { $('support-question').value = ''; }
  }
});
$('support-form').addEventListener('submit', event => {
  event.preventDefault();
  supportChat.submit($('support-question').value);
});
$('clear-support').addEventListener('click', () => {
  if (!supportChat.isBusy()) { supportChat.reset(); $('support-question').focus(); }
});
const refundRequest = ResolveDeskRefund.createRefundController({
 getToken:()=>state.token,
 request:(id,body)=>api('/api/orders/'+id+(body?'/refund-proposals':'/refund-assessment'),{method:body?'POST':'GET',body,privateRequest:true}),
 view:{
  reset(){ $('refund-order').value='';$('refund-confirmation').hidden=true;$('refund-status').textContent='';$('refund-error').textContent='';},
  pending(busy){for(const id of ['refund-order','refund-check','refund-confirm','refund-decline'])$(id).disabled=busy;},
  error(text){$('refund-error').textContent=text;},
  quote(value){$('refund-confirmation').hidden=!value;$('refund-status').textContent='';if(value)$('refund-terms').textContent=`Order ${value.order_id} · ${money(value.amount_pence,value.currency)} · Policy ${value.policy_version}`;},
  result(text){$('refund-status').textContent=text;}
 }
});
$('refund-check-form').addEventListener('submit',event=>{event.preventDefault();refundRequest.assess($('refund-order').value);});
$('refund-order').addEventListener('input',()=>{const value=$('refund-order').value;refundRequest.reset();$('refund-order').value=value;});
$('refund-confirm').addEventListener('click',()=>refundRequest.confirm());
$('refund-decline').addEventListener('click',()=>refundRequest.reset());
const requestLabels={
 pending_approval:['Awaiting staff review','Your request is saved and waiting for a staff decision. The order has not been cancelled by this request.'],
 approved_not_executed:['Approved — not yet executed','Staff approved your request. Its cancellation and simulated refund have not yet been carried out.'],
 rejected:['Rejected','Staff rejected this request. No refund was executed by this request. Contact support if you need help.'],
 simulated_completed:['Simulated refund completed','The demo cancellation and refund were recorded. No real money moved.'],
 status_unavailable:['Status unavailable','We cannot confirm this request’s status. Please contact support.']
};
const requestHistory=ResolveDeskRequestHistory.createHistoryController({
 getToken:()=>state.token,
 request:(limit,offset)=>api(`/api/refund-requests?limit=${limit}&offset=${offset}`,{privateRequest:true}),
 view:{
  clear(){$('request-list').replaceChildren();$('requests-status').textContent='';$('requests-page').textContent='';$('requests-previous').disabled=$('requests-next').disabled=true;},
  pending(busy){$('refresh-requests').disabled=busy;if(busy){$('requests-status').textContent='Loading your requests…';$('requests-previous').disabled=$('requests-next').disabled=true;}},
  error(text){$('requests-status').textContent=text;},
  render(data,offset,pageSize){
   $('requests-status').textContent=data.requests.length?'':'No refund requests on this page. Submitted requests will appear here.';
   $('requests-page').textContent=data.total?`${Math.min(offset+1,data.total)}–${Math.min(offset+data.requests.length,data.total)} of ${data.total}`:'No requests';
   $('requests-previous').disabled=offset===0;$('requests-next').disabled=!data.has_more;
   for(const p of data.requests){
    const [label,explanation]=requestLabels[p.status]||requestLabels.status_unavailable;
    const card=element('article',undefined,'order-card request-history-card'),left=element('div'),right=element('div',undefined,'right');
    left.append(element('h3',p.order_id),element('span',label,'badge'),element('p',explanation),element('p','Request ID: '+p.proposal_id,'small muted'));
    for(const [name,date] of [['Submitted',p.created_at],['Decision recorded',p.decided_at],['Simulation recorded',p.executed_at]])if(date)left.append(element('p',name+': '+new Date(date).toLocaleString('en-GB'),'small muted'));
    right.append(element('p',money(p.amount_pence,p.currency)));
    const link=element('a','View order ','button secondary');link.href='#order/'+p.order_id;right.append(link);card.append(left,right);$('request-list').append(card);
   }
  }
 }
});
$('refresh-requests').addEventListener('click',()=>requestHistory.refresh());
$('requests-previous').addEventListener('click',()=>requestHistory.previous());
$('requests-next').addEventListener('click',()=>requestHistory.next());
$('search').addEventListener('input',renderProducts);$('category').addEventListener('change',renderProducts);$('retry-products').addEventListener('click',loadProducts);$('refresh-orders').addEventListener('click',()=>{state.offset=0;route();});$('previous-page').addEventListener('click',()=>{state.offset=Math.max(0,state.offset-state.pageSize);route();});$('next-page').addEventListener('click',()=>{state.offset+=state.pageSize;route();});$('retry-detail').addEventListener('click',route);window.addEventListener('hashchange',route);
$('login-submit').disabled=true;
(async()=>{try{const data=await ResolveDeskAuth.restore();if(data){if(data.user.role==='staff'){location.replace('/staff');return;}state.token=data.access_token;state.user=data.user;claimCart();state.expiry=setTimeout(expire,data.expires_in*1000);$('account-label').textContent=data.user.username;$('account-button').textContent='Sign out';}}catch(e){message(e.message);}finally{$('login-submit').disabled=false;}route();})();

async function loadProduct(id){
 const version=state.version;$('product-content').hidden=true;$('retry-product').hidden=true;$('product-status').textContent='Loading product…';
 try{const data=await api('/api/products/'+id);if(version!==state.version)return;
 const p=data.product,d=data.details;$('add-cart').onclick=()=>addItem(p);$('product-title').textContent=p.name;$('product-category').textContent=p.category;$('product-price').textContent=money(p.price_pence,p.currency);$('product-description').textContent=p.description;$('product-overview').textContent=d.overview;
 $('product-image').replaceChildren(illustration(p.product_id,p.name));$('product-features').replaceChildren(...d.features.map(value=>element('li',value)));$('product-specifications').replaceChildren();
 for(const [key,value] of Object.entries({'Product code':p.product_id,...d.specifications}))$('product-specifications').append(element('dt',key),element('dd',value));
 $('product-status').textContent='';$('product-content').hidden=false;
 }catch(e){if(version===state.version){$('product-status').textContent=e.message;$('retry-product').hidden=false;}}
}
$('retry-product').addEventListener('click',route);

// A cart belongs to this tab. Only checkout writes an order to the server.
function readCart(){
  const cart=JSON.parse(sessionStorage.getItem('resolvedesk.cart') || 'null');
  if(cart && (!cart.owner || cart.owner===state.user?.user_id))return cart;
  return {items:[],owner:state.user?.user_id};
}
function updateCartCount(){
  $('cart-count').textContent=readCart().items.reduce((sum,item)=>sum+item.quantity,0);
}
function saveCart(cart){
  cart.request_id=crypto.randomUUID();
  sessionStorage.setItem('resolvedesk.cart',JSON.stringify(cart));
  updateCartCount();
}
function claimCart(){
  const cart=readCart();
  if(!cart.owner && cart.items.length){
    cart.owner=state.user.user_id;
    saveCart(cart);
  }
}
function cartButton(product){
  const button=element('button','Add to cart','button primary');
  button.setAttribute('aria-label','Add '+product.name+' to cart');
  button.onclick=()=>addItem(product);
  return button;
}
function addItem(product){
  if(placing)return;
  const cart=readCart();
  const line=cart.items.find(i=>i.product_id===product.product_id);
  if(line?.quantity===10){message('You can add up to 10 of each product.');return;}
  if(line)line.quantity++;
  else cart.items.push({product_id:product.product_id,quantity:1});
  saveCart(cart);
  message('');
  navigate('#cart');
}
async function showCart(){
  const version=state.version;
  $('cart-layout').hidden=true;
  $('cart-error').textContent='';
  $('cart-status').textContent='Loading cart…';
  try{
    const {products}=await api('/api/products');
    if(version===state.version)renderCart(products,false);
  }catch(e){if(version===state.version)$('cart-status').textContent=e.message;}
}
function renderCart(products,review){
  const cart=readCart();
  const list=$('cart-items');
  list.replaceChildren();
  $('cart-title').textContent=review?'Review your order':'Your cart';
  $('cart-layout').hidden=!cart.items.length;
  $('cart-status').textContent=cart.items.length?'':'Your cart is empty. Choose a product from the catalogue to get started.';
  $('cart-error').textContent='';
  let total=0;
  for(const line of cart.items){
    const p=products.find(p=>p.product_id===line.product_id);
    if(!p)throw Error('Product unavailable. Please start a fresh demo.');
    const row=element('div',undefined,'item cart-row');
    const info=element('div');
    const subtotal=p.price_pence*line.quantity;
    total+=subtotal;
    info.append(element('h3',p.name),element('p',money(p.price_pence)+' each'));
    if(review)info.append(element('p','Quantity: '+line.quantity));
    else{
      const quantity=element('select');
      quantity.setAttribute('aria-label','Quantity for '+p.name);
      for(let i=1;i<=10;i++)quantity.add(new Option('Qty: '+i,i,false,i===line.quantity));
      const remove=element('button','Remove','button secondary');
      remove.setAttribute('aria-label','Remove '+p.name);
      function change(qty){
        if(placing)return;
        line.quantity=qty;
        cart.items=cart.items.filter(i=>i.quantity>0);
        saveCart(cart);
        renderCart(products,false);
      }
      quantity.onchange=()=>change(Number(quantity.value));
      remove.onclick=()=>change(0);
      info.append(quantity,remove);
    }
    row.append(illustration(p.product_id,p.name),info,element('strong',money(subtotal)));
    list.append(row);
  }
  $('cart-total').textContent=money(total);
  const next=$('cart-review');
  next.hidden=review;
  next.textContent=state.token?'Review order':$('try-customer')?'Continue as customer':'Sign in to checkout';
  next.onclick=()=>{
    if(state.token){renderCart(products,true);$('cart-place').focus();}
    else if($('try-customer'))$('try-customer').click();
    else { $('cart-view').hidden=true;$('login-view').hidden=false;$('username').focus(); }
  };
  $('cart-confirm').hidden=!review;
  $('cart-edit').onclick=()=>renderCart(products,false);
  $('cart-place').onclick=async()=>{
    if(placing || !review)return;
    placing=true;
    $('cart-place').disabled=$('cart-edit').disabled=true;
    const token=state.token;
    try{
      const order=await api('/api/orders/checkout',{method:'POST',privateRequest:true,
        body:{items:cart.items,request_id:cart.request_id,confirmed:true,total_pence:total}});
      if(token!==state.token)return;
      sessionStorage.removeItem('resolvedesk.cart');
      updateCartCount();
      state.offset=0;
      lastPlaced=order.order_id;
      navigate('#order/'+lastPlaced);
    }catch(e){
      if(token===state.token)$('cart-error').textContent=e.message;
    }finally{
      placing=false;
      $('cart-place').disabled=$('cart-edit').disabled=false;
    }
  };
}
