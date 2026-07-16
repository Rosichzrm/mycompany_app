/* static/js/main.js */

/**
 * РЕАКТИВНАЯ ПОДСВЕТКА САЙДБАРА
 * Динамически сканирует текущий URL и подсвечивает нужную доменную вкладку меню.
 */
function updateActiveMenu() {
    const currentPath = window.location.pathname;
    
    // Собираем все ссылки и сортируем их по длине href, чтобы исключить ложные срабатывания
    const links = Array.from(document.querySelectorAll('.nav-link'))
        .filter(link => link.getAttribute('href'))
        .sort((a, b) => b.getAttribute('href').length - a.getAttribute('href').length);

    let foundActive = false;
    
    links.forEach(link => {
        const href = link.getAttribute('href');
        link.classList.remove('active');
        
        if (foundActive) return;

        // Паттерны совпадения путей с учетом кастомного расположения конструктора СЭД
        if (currentPath === href || 
           (href !== '/' && href !== '/dashboard' && currentPath.startsWith(href + '/')) ||
           (currentPath.startsWith('/admin/manage') && href === '/dashboard/manage') ||
           (currentPath.startsWith('/dashboard/manage') && href.includes('roles-widgets'))) {
            
            link.classList.add('active');
            foundActive = true;
        }
    });

    // Дефолтный откат на главную страницу, если точного совпадения не найдено
    if (!foundActive && (currentPath === '/' || currentPath === '/dashboard')) {
        const homeLink = document.querySelector('.nav-link[href="/dashboard"]') || document.querySelector('.nav-link[href="/"]');
        if (homeLink) homeLink.classList.add('active');
    }
}

/**
 * ФИКС ЖИЗНЕННОГО ЦИКЛА HTMX:
 * Вместо DOMContentLoaded используем hx-on события или htmx.onLoad.
 * Это гарантирует выполнение скрипта на каждый внутренний клик по меню без перезагрузок.
 */
htmx.onLoad(function(target) {
    // Выполняем пересчет активной вкладки сайдбара
    updateActiveMenu();
    
    // Инициализация стартовых всплывающих уведомлений (Тостов)
    const toast = document.getElementById('toast-notification');
    if (toast && !toast.dataset.initialized) {
        toast.dataset.initialized = "true";
        toast.style.transition = "all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275)";
        toast.style.transform = 'translateX(120%)';
        
        setTimeout(() => { toast.style.transform = 'translateX(0)'; }, 50);
        setTimeout(() => { closeToast(); }, 4000);
    }
});

/**
 * Плавное закрытие и удаление тоста из DOM
 */
function closeToast() {
    const toast = document.getElementById('toast-notification');
    if (toast) {
        toast.style.transform = 'translateX(120%)';
        setTimeout(() => { toast.remove(); }, 300);
    }
}

/**
 * Глобальные события для динамических тостов, прилетающих из AJAX/HTMX ответов бэкенда
 */
document.body.addEventListener('htmx:afterSwap', function(evt) {
    const toast = document.getElementById("toast-notification");
    if (toast && !toast.dataset.initialized) {
        toast.dataset.initialized = "true";
        toast.style.transition = "all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275)";
        toast.style.opacity = "0";
        toast.style.transform = "translateX(100px)";
        
        setTimeout(() => { toast.style.opacity = "1"; toast.style.transform = "translateX(0)"; }, 20);
        setTimeout(() => { 
            toast.style.opacity = "0"; 
            toast.style.transform = "translateX(100px)"; 
            setTimeout(() => { toast.remove(); }, 400); 
        }, 4000);
    }

    // Повторная перепроверка сайдбара при ленивой подгрузке фрагментов страниц
    updateActiveMenu();
});

/**
 * УЛЬТИМАТИВНОЕ РАСШИРЕНИЕ HTMX ДЛЯ ВАЛИДАЦИИ С КОРРЕКТНЫМ JSON (FastAPI Совместимость)
 */
htmx.defineExtension('json-enc', {
    onEvent: function (name, evt) {
        if (name === "htmx:configRequest") {
            evt.detail.headers['Content-Type'] = 'application/json';
        }
    },
    encodeParameters: function (xhr, parameters, elt) {
        xhr.overrideMimeType('application/json');
        
        // Кастинг массивов для корректного прохождения схем Pydantic v2 в тестах pytest
        if (parameters['commission_ids'] && typeof parameters['commission_ids'] === 'string') {
            try { 
                parameters['commission_ids'] = JSON.parse(parameters['commission_ids']); 
            } catch(e) {
                // Если пришла строка через запятую (из HTMX-формы), превращаем в честный массив чисел
                parameters['commission_ids'] = parameters['commission_ids'].split(',').map(Number);
            }
        }
        
        // Строгая валидация типов: переводим строки форм в валидные int перед сериализацией
        if (parameters['warehouse_id']) parameters['warehouse_id'] = parseInt(parameters['warehouse_id'], 10);
        if (parameters['target_warehouse_id']) parameters['target_warehouse_id'] = parseInt(parameters['target_warehouse_id'], 10);

        // Превращаем пустые строки полей в чистый null (перевод в Optional типы бэкенда)
        Object.keys(parameters).forEach(key => {
            if (parameters[key] === "" || parameters[key] === undefined) {
                parameters[key] = null;
            }
        });
        
        return JSON.stringify(parameters);
    }
});

/**
 * РЕАКТИВНЫЙ ОРКЕСТРАТОР КОРПОРАТИВНОГО ЧАТА (WebSockets & HTMX)
 * ФИКС СТАРТОВОГО СКРОЛЛА: Привязан к htmx:afterSettle с задержкой 
 * для компенсации рендеринга тяжелых jfif/jpg миниатюр!
 */
document.addEventListener("htmx:afterSettle", function(evt) {
    const container = document.getElementById("chat-history-container");
    if (!container) return;

    // Принудительный скролл вниз с задержкой 50мс после вставки DOM
    setTimeout(function() {
        container.scrollTop = container.scrollHeight;
    }, 50);

    const inputField = document.getElementById("chat-message-input-field");
    if (inputField) { inputField.focus(); }
});

/**
 * Клиентский обработчик выбора пачки файлов-вложений
 */
function handleChatFileSelect(input) {
    if (input.files && input.files.length > 0) {
        const count = input.files.length;
        // Формируем аккуратный текст-счетчик ("Выбрано файлов: 3")
        document.getElementById("chat-selected-file-name").textContent = "Выбрано пакетом файлов: " + count;
        document.getElementById("chat-file-preview-zone").classList.remove("d-none");
        
        const inputField = document.getElementById("chat-message-input-field");
        if (inputField) {
            inputField.placeholder = "Добавьте описание к первому файлу пачки (необязательно)...";
        }
    }
}

/**
 * Сброс выбранного пакета вложений
 */
function clearSelectedChatFile() {
    const input = document.getElementById("chat-file-hidden-input");
    if (input) { input.value = ""; }
    document.getElementById("chat-file-preview-zone").classList.add("d-none");
    
    const inputField = document.getElementById("chat-message-input-field");
    if (inputField) {
        inputField.placeholder = "Напишите рабочее сообщение или прикрепите документы...";
    }
}

/**
 * УМНЫЙ РАСПРЕДЕЛИТЕЛЬ ТРАФИКА ЧАТА ПТО
 * Разделяет бинарный поток файлов (POST) и текстовые реплики (WebSocket)
 */
function handleChatFormSubmit(event) {
    const fileInput = document.getElementById("chat-file-hidden-input");
    const textField = document.getElementById("chat-message-input-field");
    const form = document.getElementById("chat-mega-form");
    
    // СТРОГИЙ ФИКС СИНТАКСИСА: Используем .trim() вместо Python-метода .strip()!
    const textValue = textField && textField.value ? textField.value.trim() : "";
    const hasFile = fileInput && fileInput.value ? true : false;
    
    // Защита от отправки абсолютно пустых пакетов (если прораб кликнул случайно)
    if (!hasFile && !textValue) {
        event.preventDefault();
        return false;
    }
    
    // Сценарий А: Файла нет — даем зеленый свет нативной отправке HTMX в WebSocket (ws-send)
    if (!hasFile) {
        if (textField) { 
            // Мягко очищаем инпут через 10мс, когда пакет улетит в шину сокетов
            setTimeout(function() { textField.value = ""; }, 100); 
        }
        return true; 
    }
    
    // Сценарий Б: Есть вложение (картинка/документ) — блокируем сокет и пускаем через POST REST API
    event.preventDefault();
    
    htmx.ajax('POST', '/chat/upload-attachment', {
        source: form,
        swap: 'none'
    }).then(function() {
        // После успешной асинхронной отгрузки пачки файлов очищаем форму
        if (form) form.reset();
        clearSelectedChatFile();
        
        // Удаляем заглушку пустого чата с экрана
        const emptyStub = document.getElementById("chat-empty-stub");
        if (emptyStub) emptyStub.remove();
    });
    
    return false;
}

/**
 * Переключатель мобильного сайдбара (выдвижение / скрытие)
 */
function toggleMobileSidebar(event) {
    if (event) event.stopPropagation();
    
    const sidebar = document.querySelector('.sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');
    
    if (sidebar && backdrop) {
        const isOpen = sidebar.classList.toggle('sidebar-open');
        
        if (isOpen) {
            backdrop.classList.remove('d-none');
            document.body.style.overflow = 'hidden'; // Блокируем скролл страницы под меню
        } else {
            backdrop.classList.add('d-none');
            document.body.style.overflow = '';        // Возвращаем скролл
        }
    }
}

// Автоматическое закрытие сайдбара при асинхронных HTMX-переходах по пунктам меню
document.addEventListener("htmx:afterSettle", function() {
    const sidebar = document.querySelector('.sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');
    
    if (sidebar && sidebar.classList.contains('sidebar-open')) {
        sidebar.classList.remove('sidebar-open');
        if (backdrop) backdrop.classList.add('d-none');
        document.body.style.overflow = '';
    }
});

/**
 * Модальный просмотрщик прикрепленных фотографий чата ПТО
 */
function openChatImageModal(imageSrc, fileName) {
    const modalContent = document.getElementById("modal-content");
    if (!modalContent) return;
    
    // Пересобираем внутреннюю разметку модалки под нужды медиа-компонента
    modalContent.innerHTML = `
        <div class="modal-header border-0 bg-dark text-white p-3 rounded-top-3">
            <h6 class="modal-title fw-semibold font-monospace small"><i class="bi bi-image me-2 text-info"></i>Просмотр вложения: ${fileName}</h6>
            <button type="button" class="btn-close btn-close-white shadow-none" data-bs-dismiss="modal" aria-label="Закрыть"></button>
        </div>
        <div class="modal-body p-0 bg-dark d-flex align-items-center justify-content-center text-center overflow-hidden rounded-bottom-3" style="min-height: 300px; max-height: 80vh;">
            <img src="${imageSrc}" class="img-fluid shadow-lg" style="max-height: 78vh; object-fit: contain; width: auto;" alt="${fileName}">
        </div>
    `;
}

/**
 * Валидатор гибридной отправки формы чата
 */
function handleChatFormSubmit(event) {
    const fileInput = document.getElementById("chat-file-hidden-input");
    const textField = document.getElementById("chat-message-input-field");
    const form = document.getElementById("chat-mega-form");
	
    const textValue = textField && textField.value ? textField.value.trim() : "";
    const hasFile = fileInput && fileInput.value ? true : false;
    
    // Проверяем тотальную пустоту (защита от случайных ложных кликов прорабов)
    if (!hasFile && !textValue) {
        event.preventDefault();
        return false;
    }
    
    // Сценарий А: Файла нет — даем зеленый свет нативной отправке HTMX в WebSocket (ws-send)
    if (!hasFile) {
        if (textField) { 
            // Мягко очищаем инпут через 10мс, когда пакет улетит в шину сокетов
            setTimeout(function() { textField.value = ""; }, 10); 
        }
        return true; 
    }
    
    // Сценарий Б: Есть вложение (картинка/документ) — блокируем сокет и пускаем через POST REST API
    event.preventDefault();
    
    htmx.ajax('POST', '/chat/upload-attachment', {
        source: form, 
        swap: 'none'
    }).then(function() {
        // Очищаем форму только в случае успешного AJAX-ответа от Python-сервера
        if (form) { form.reset(); }
        clearSelectedChatFile();
        
        // Удаляем заглушку пустого чата с экрана
        const emptyStub = document.getElementById("chat-empty-stub");
        if (emptyStub) { emptyStub.remove(); }
    });
    
    return false;
}