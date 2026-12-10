// 点击截图放大 Lightbox
document.addEventListener('DOMContentLoaded', () => {
  const isChinese = document.documentElement.lang.toLowerCase() === 'zh-hans';
  const labels = isChinese
    ? {
        preview: '截图预览',
        close: '关闭预览',
        enlarge: '放大查看截图',
        enlarged: '放大查看的截图',
      }
    : {
        preview: 'Screenshot preview',
        close: 'Close preview',
        enlarge: 'Enlarge screenshot',
        enlarged: 'Enlarged screenshot',
      };
  const lightbox = document.createElement('div');
  lightbox.className = 'lightbox';
  lightbox.setAttribute('role', 'dialog');
  lightbox.setAttribute('aria-modal', 'true');
  lightbox.setAttribute('aria-label', labels.preview);
  lightbox.innerHTML = `<button class="lightbox-close" aria-label="${labels.close}">✕</button>`;
  document.body.appendChild(lightbox);

  const lightboxImg = document.createElement('img');
  const closeBtn = lightbox.querySelector('.lightbox-close');

  const closeLightbox = () => {
    lightbox.classList.remove('active');
    lightboxImg.remove();
    lightboxImg.removeAttribute('src');
    document.body.style.overflow = '';
  };

  lightbox.addEventListener('click', (e) => {
    if (e.target !== lightboxImg) {
      closeLightbox();
    }
  });

  closeBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    closeLightbox();
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && lightbox.classList.contains('active')) {
      closeLightbox();
    }
  });

  document.querySelectorAll('.screenshot-grid figure img').forEach((img) => {
    const media = img.parentElement.tagName.toLowerCase() === 'picture' ? img.parentElement : img;
    const parent = media.parentElement;
    if (!parent.classList.contains('screenshot-trigger')) {
      const trigger = document.createElement('a');
      trigger.className = 'screenshot-trigger';
      trigger.href = img.currentSrc || img.src;
      trigger.setAttribute('aria-label', labels.enlarge);
      parent.insertBefore(trigger, media);
      trigger.appendChild(media);

      trigger.addEventListener('click', (e) => {
        e.preventDefault();
        lightboxImg.src = img.currentSrc || img.src;
        lightboxImg.alt = img.alt || labels.enlarged;
        lightbox.appendChild(lightboxImg);
        lightbox.classList.add('active');
        document.body.style.overflow = 'hidden';
      });
    }
  });
});
