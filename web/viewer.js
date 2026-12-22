'use strict';
document.querySelectorAll('.seo-media img,.seo-media video').forEach(media=>{media.addEventListener('contextmenu',event=>event.preventDefault());media.draggable=false;if(media.tagName==='VIDEO'){media.disablePictureInPicture=true;media.disableRemotePlayback=true;}});
