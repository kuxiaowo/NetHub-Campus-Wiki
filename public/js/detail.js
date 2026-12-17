const projectDetail = document.querySelector('#projectDetail');
const detailBreadcrumb = document.querySelector('#detailBreadcrumb');
const params = new URLSearchParams(window.location.search);
const id = params.get('id');
let currentProject = null;
const MAX_PROJECT_UPDATE_PHOTO_BYTES = 5 * 1024 * 1024;

const CAS_LABELS = [
  ['creativity', 'Creativity'],
  ['activity', 'Activity'],
  ['service', 'Service'],
];

function cleanText(value) {
  return String(value ?? '').trim();
}

function firstFilled(...values) {
  return values.map(cleanText).find(Boolean) || '';
}

function tryJson(value) {
  if (typeof value !== 'string') return value;
  const text = value.trim();
  if (!text || !['[', '{'].includes(text[0])) return value;
  try {
    return JSON.parse(text);
  } catch {
    return value;
  }
}

function asArray(value) {
  const parsed = tryJson(value);
  if (Array.isArray(parsed)) return parsed;
  if (parsed && typeof parsed === 'object') return [parsed];
  return cleanText(parsed) ? [parsed] : [];
}

function safeDetailUrl(value) {
  const raw = cleanText(value);
  if (!raw) return null;
  const url = safeExternalUrl(raw);
  return url === '#' ? null : url;
}

function isImageUrl(value) {
  const url = cleanText(value).toLowerCase();
  return /\.(png|jpe?g|webp|gif|avif)(\?|#|$)/i.test(url)
    || url.includes('picsum.photos')
    || url.includes('images.unsplash.com');
}

function isVideoUrl(value) {
  return /\.(mp4|webm|ogg|mov)(\?|#|$)/i.test(cleanText(value).toLowerCase());
}

function initials(value) {
  const text = cleanText(value) || 'N';
  return escapeHtml(text.slice(0, 2).toUpperCase());
}

function formatDate(value) {
  const raw = cleanText(value);
  if (!raw) return '';
  return formatProjectUpdateDate(raw);
}

function renderBreadcrumb(project) {
  const category = cleanText(project.category);
  detailBreadcrumb.innerHTML = ui`
    <a href="/projects.html">项目库</a>
    ${category ? ui`<a href="/projects.html?category=${encodeURIComponent(category)}">${escapeHtml(category)}</a>` : ''}
    <span>${escapeHtml(project.name || tr('项目详情'))}</span>
  `;
}

function enabledCasTags(cas) {
  const tags = CAS_LABELS.filter(([key]) => Boolean(cas?.[key]));
  if (!tags.length) return ui`<span class="detail-chip muted">未标注 CAS</span>`;
  return tags.map(([key, label]) => (
    ui`<span class="detail-chip cas-${key}">${escapeHtml(label)}</span>`
  )).join('');
}

function mediaUrl(item) {
  return typeof item === 'object' && item !== null
    ? firstFilled(item.url, item.src, item.href, item.poster, item.cover, item.thumbnail)
    : cleanText(item);
}

function mediaKind(item) {
  if (typeof item !== 'object' || item === null) return '';
  return firstFilled(item.type, item.kind, item.mediaType).toLowerCase();
}

function renderHero(project) {
  const summary = truncateText(project.description || '', 128);
  const year = cleanText(project.year);
  const category = cleanText(project.category);

  return ui`
    <section class="card detail-hero">
      ${projectIconImage(project, { className: 'detail-hero-visual project-visual' })}
      <div class="detail-hero-copy">
        <h1>${escapeHtml(project.name || tr('未命名项目'))}</h1>
        <div class="detail-hero-meta">
          ${category ? ui`<span class="detail-chip primary">${escapeHtml(category)}</span>` : ''}
          ${year ? ui`<span class="detail-chip">${escapeHtml(year)}</span>` : ''}
        </div>
        ${summary ? ui`<p>${escapeHtml(summary)}</p>` : ''}
        <div class="detail-cas-tags">${enabledCasTags(project.cas)}</div>
      </div>
    </section>
  `;
}

function renderIntro(project) {
  return ui`
    <section class="card detail-intro">
      <div class="detail-section-copy">
        <h2><span></span>项目简介</h2>
        <p>${escapeHtml(project.description || tr('暂无项目简介。'))}</p>
      </div>
    </section>
  `;
}

function normalizeImages(value) {
  return asArray(value)
    .map((item) => ({ url: safeDetailUrl(mediaUrl(item)), kind: mediaKind(item) }))
    .filter((item) => item.url && (item.kind === 'image' || item.kind === 'photo' || isImageUrl(item.url)))
    .map((item) => item.url);
}

function normalizeVideos(value) {
  return asArray(value).map((item) => {
    if (typeof item === 'object' && item !== null) {
      const src = safeDetailUrl(firstFilled(item.url, item.src, item.href));
      if (!src) return null;
      return {
        src,
        poster: safeDetailUrl(firstFilled(item.poster, item.cover, item.thumbnail)),
        duration: cleanText(item.duration),
        title: cleanText(item.title),
      };
    }
    const src = safeDetailUrl(item);
    return src ? { src, poster: null, duration: '', title: '' } : null;
  }).filter(Boolean).filter((item) => {
    const source = asArray(value).find((candidate) => safeDetailUrl(mediaUrl(candidate)) === item.src);
    const kind = mediaKind(source);
    return kind.startsWith('video') || isVideoUrl(item.src) || item.poster;
  });
}

function metricValue(...values) {
  const value = values.find((item) => item !== undefined && item !== null && item !== '');
  if (value === undefined) return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function normalizeUpdates(project) {
  const rawUpdates = asArray(project.updates);

  const updates = rawUpdates.map((item, index) => {
    if (item && typeof item === 'object') {
      const publisher = item.publisher || item.author || item.user || {};
      const boundMember = asArray(project.memberList).find(
        (member) => String(member?.personId || '') === String(item.authorPersonId || ''),
      ) || asArray(project.memberList).find(
        (member) => String(member?.userId || '') === String(item.authorUserId || ''),
      ) || {};
      const content = firstFilled(item.content, item.text, item.body, item.title, item.message);
      const images = [
        ...normalizeImages(item.images),
        ...normalizeImages(item.photos),
        ...normalizeImages(item.media),
      ];
      const videos = [
        ...normalizeVideos(item.video),
        ...normalizeVideos(item.videos),
        ...normalizeVideos(item.media),
      ];
      const metrics = item.metrics || {};
      const actions = item.actions || {};

      return {
        index,
        id: cleanText(item.id),
        author: firstFilled(boundMember.name, item.authorName, publisher.name, publisher.displayName, project.leader, tr('项目成员')),
        avatar: safeDetailUrl(firstFilled(boundMember.avatarUrl, publisher.avatar, item.avatar)),
        role: firstFilled(boundMember.role, item.authorRole, publisher.role, item.role, item.isLeader ? 'leader' : ''),
        date: firstFilled(item.createdAt, item.date, item.time),
        content,
        images,
        videos,
        likes: metricValue(item.likes, item.likeCount, item.likesCount, metrics.likes, metrics.likeCount, actions.likes, actions.likeCount),
        shares: metricValue(item.shares, item.shareCount, item.sharesCount, metrics.shares, metrics.shareCount, actions.shares, actions.shareCount),
        canDelete: Boolean(item.canDelete),
      };
    }

    return {
      index,
      id: '',
      author: firstFilled(project.leader, tr('项目成员')),
      avatar: null,
      role: index === 0 && project.leader ? 'leader' : 'member',
      date: '',
      content: cleanText(item),
      images: [],
      videos: [],
      likes: null,
      shares: null,
      canDelete: false,
    };
  }).filter((item) => item.content || item.images.length || item.videos.length);

  return updates.sort((a, b) => {
    const timeA = projectUpdateTimestamp(a.date)?.getTime();
    const timeB = projectUpdateTimestamp(b.date)?.getTime();
    if (timeA === undefined || timeB === undefined || timeA === timeB) return a.index - b.index;
    return timeB - timeA;
  });
}

function renderMediaImages(images, title) {
  if (!images.length) return '';
  const visible = images.slice(0, 9);
  const more = images.length - visible.length;
  const mode = visible.length === 1 ? 'single' : visible.length <= 4 ? 'few' : 'many';
  return ui`
    <div class="feed-media-grid ${mode}">
      ${visible.map((url, index) => ui`
        <div class="feed-image image-frame">
          <img src="${escapeHtml(url)}" alt="${escapeHtml(title)} 动态图片 ${index + 1}" data-fallback loading="lazy" />
          ${more > 0 && index === visible.length - 1 ? ui`<span class="feed-more">+${more}</span>` : ''}
        </div>
      `).join('')}
    </div>
  `;
}

function renderVideos(videos, title) {
  if (!videos.length) return '';
  return ui`<div class="feed-video-list">${videos.map((video) => {
    if (isVideoUrl(video.src)) {
      return ui`
        <div class="feed-video">
          <video controls preload="metadata" ${video.poster ? `poster="${escapeHtml(video.poster)}"` : ''}>
            <source src="${escapeHtml(video.src)}" />
          </video>
          ${video.duration ? ui`<span>${escapeHtml(video.duration)}</span>` : ''}
        </div>
      `;
    }
    return ui`
      <a class="feed-video-link image-frame" href="${escapeHtml(video.src)}" target="_blank" rel="noreferrer">
        ${video.poster ? ui`<img src="${escapeHtml(video.poster)}" alt="${escapeHtml(video.title || title)} 视频封面" data-fallback loading="lazy" />` : ''}
        <span class="play-mark">▶</span>
        ${video.duration ? ui`<small>${escapeHtml(video.duration)}</small>` : ''}
      </a>
    `;
  }).join('')}</div>`;
}

function renderUpdateActions(item) {
  const actions = [
    item.likes !== null ? [tr('赞'), item.likes] : null,
    item.shares !== null ? [tr('分享'), item.shares] : null,
  ].filter(Boolean);
  if (!actions.length) return '';
  return ui`<div class="feed-actions">${actions.map(([label, value]) => ui`<span>${label} ${escapeHtml(value)}</span>`).join('')}</div>`;
}

function renderFeed(project) {
  const updates = normalizeUpdates(project);
  return ui`
    <section class="detail-panel feed-panel">
      <div class="detail-panel-head">
        <h2><span></span>CAS 动态</h2>
        <div class="detail-panel-actions">
          ${updates.length ? ui`<small>最新动态</small>` : ''}
        </div>
      </div>
      ${updates.length ? ui`
        <div class="feed-list">
          ${updates.map((item) => ui`
            <article class="feed-card">
              <header class="feed-card-head">
                <span class="member-avatar feed-avatar" data-initial="${initials(item.author)}">
                  ${item.avatar ? ui`<img src="${escapeHtml(item.avatar)}" alt="${escapeHtml(item.author)}" data-fallback loading="lazy" />` : ''}
                </span>
                <div>
                  <strong>${escapeHtml(item.author)}</strong>
                  <div class="feed-meta">
                    ${item.role ? ui`<span>${memberRoleMarkup(item.role)}</span>` : ''}
                    <time>${item.date ? escapeHtml(formatDate(item.date)) : tr('发布时间未记录')}</time>
                  </div>
                </div>
              </header>
              ${item.content ? ui`<p>${escapeHtml(item.content)}</p>` : ''}
              ${renderMediaImages(item.images, project.name || tr('项目'))}
              ${renderVideos(item.videos, project.name || tr('项目'))}
              ${renderUpdateActions(item)}
            </article>
          `).join('')}
        </div>
      ` : ui`<div class="empty detail-empty">暂无项目动态。</div>`}
    </section>
  `;
}

function bindDetailInteractions() {
  document.querySelectorAll('img[data-fallback]:not(.member-avatar img)').forEach((img) => {
    img.addEventListener('error', () => {
      const frame = img.closest('.image-frame, .project-visual, .member-avatar');
      frame?.classList.remove('has-image');
      frame?.classList.add('is-failed');
      img.remove();
    }, { once: true });
  });

  projectMembers.bind(projectDetail);


}

function renderProject(project) {
  currentProject = project;
  document.title = `${project.name || tr('项目详情')} - NetHub Campus Wiki`;
  renderBreadcrumb(project);
  projectDetail.innerHTML = ui`
    ${renderHero(project)}
    ${renderIntro(project)}
    <div class="detail-main-grid">
      ${renderFeed(project)}
      ${projectMembers.render(project)}
    </div>
  `;
  bindDetailInteractions();
}

function renderError(message) {
  detailBreadcrumb.innerHTML = ui`<a href="/projects.html">项目库</a><span>无法加载</span>`;
  projectDetail.innerHTML = ui`
    <section class="card detail-state">
      <h1>项目暂时无法显示</h1>
      <p>${escapeHtml(message || tr('请稍后重试。'))}</p>
      <a class="button secondary" href="/projects.html">返回项目库</a>
    </section>
  `;
}

async function loadDetail() {
  if (!id) {
    renderError(tr('缺少项目 ID。'));
    return;
  }

  try {
    const result = await request(`/projects/${encodeURIComponent(id)}`);
    renderProject(result.data || {});
  } catch (error) {
    renderError(error.message);
  }
}

loadDetail();
