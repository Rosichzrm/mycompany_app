// Подсветка меню
function updateActiveMenu() {
    const currentPath = window.location.pathname;
    const links = Array.from(document.querySelectorAll('.nav-link'))
        .filter(link => link.getAttribute('href'))
        .sort((a, b) => b.getAttribute('href').length - a.getAttribute('href').length);

    let foundActive = false;
    links.forEach(link => {
        const href = link.getAttribute('href');
        link.classList.remove('active');
        if (foundActive) return;

        if (currentPath === href || 
           (href !== '/' && href !== '/dashboard' && currentPath.startsWith(href + '/')) ||
           (currentPath.startsWith('/admin/manage') && href === '/dashboard/manage')) {
            link.classList.add('active');
            foundActive = true;
        }
    });

    if (!foundActive && (currentPath === '/' || currentPath === '/dashboard')) {
        const homeLink = document.querySelector('.nav-link[href="/dashboard"]') || document.querySelector('.nav-link[href="/"]');
        if (homeLink) homeLink.classList.add('active');
    }
}

// Инициализация общих элементов
document.addEventListener('DOMContentLoaded', function() {
    if (typeof updateActiveMenu === 'function') {
        updateActiveMenu();
    }
    // Первичный системный тост при авторизации
    const toast = document.getElementById('toast-notification');
    if (toast) {
        toast.style.transition = "all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275)";
        toast.style.transform = 'translateX(120%)';
        setTimeout(() => { toast.style.transform = 'translateX(0)'; }, 50);
        setTimeout(() => { closeToast(); }, 4000);
    }
});

function closeToast() {
    const toast = document.getElementById('toast-notification');
    if (toast) {
        toast.style.transform = 'translateX(120%)';
        setTimeout(() => { toast.remove(); }, 300);
    }
}

/**
 * =========================================================================
 * ГЛОБАЛЬНЫЕ СОБЫТИЯ HTMX (ФИКСИРОВАННЫЙ ВАРИАНТ)
 * =========================================================================
 */
document.body.addEventListener('htmx:afterSwap', function(evt) {
    
    // А. Управление модальными окнами и их размерами
    const modalTargets = ["modals-here", "modal-content", "modal-content-target"];

    // Выполняем код модалок только если цель совпадает
    if (evt.detail && evt.detail.target && modalTargets.includes(evt.detail.target.id)) {
        const modalElement = document.getElementById('modals-here');
        
        if (modalElement) {
            const dialog = modalElement.querySelector('.modal-dialog');
            
            // Безопасно настраиваем размеры, только если диалоговое окно существует
            if (dialog) {
                const requestUrl = evt.detail.xhr ? evt.detail.xhr.responseURL : "";
                
                // Фикс размера окон
                if (requestUrl && requestUrl.includes("delete-request-modal")) {
                    dialog.classList.remove('modal-sm');
                    dialog.classList.add('modal-xl'); 
                } else {
                    dialog.classList.remove('modal-xl');
                }
            }

            // ЖЕЛЕЗОБЕТОННЫЙ ФИКС ВЫВОДА: Если сервер прислал валидное модальное окно
            if (modalElement.querySelector('.modal-dialog')) {
                let modal = bootstrap.Modal.getInstance(modalElement);
                if (!modal) {
                    modal = new bootstrap.Modal(modalElement, {
                        backdrop: 'static', 
                        keyboard: true
                    });
                }
                modal.show(); // Принудительно выводим модалку на экран!
            }
        }
    }

    // Б. Обработка динамических тостов, вставленных через HTMX
    const toast = document.getElementById("toast-notification");
    if (toast && !toast.dataset.initialized) {
        toast.dataset.initialized = "true";
        toast.style.transition = "all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275)";
        toast.style.opacity = "0";
        toast.style.transform = "translateX(100px)";
        setTimeout(() => { toast.style.opacity = "1"; toast.style.transform = "translateX(0)"; }, 20);
        setTimeout(() => { toast.style.opacity = "0"; toast.style.transform = "translateX(100px)"; setTimeout(() => { toast.remove(); }, 400); }, 4000);
    }

    if (typeof updateActiveMenu === 'function') {
        updateActiveMenu();
    }
});

document.body.addEventListener('hidden.bs.modal', function (event) {
    if (event.target.id === 'modals-here') {
        const modalContent = document.getElementById('modal-content');
        if (modalContent) modalContent.innerHTML = ''; 
    }
});

document.body.addEventListener('closeModal', function() {
    const modalElement = document.getElementById('modals-here');
    const modal = bootstrap.Modal.getInstance(modalElement);
    if (modal) modal.hide(); 
});

// Расширение JSON
htmx.defineExtension('json-enc', {
    onEvent: function (name, evt) {
        if (name === "htmx:configRequest") {
            evt.detail.headers['Content-Type'] = 'application/json';
        }
    },
    encodeParameters: function (xhr, parameters, elt) {
        xhr.overrideMimeType('application/json');
        
        if (parameters['commission_ids'] && typeof parameters['commission_ids'] === 'string') {
            try { parameters['commission_ids'] = JSON.parse(parameters['commission_ids']); } catch(e) {}
        }
        
        if (parameters['warehouse_id']) {
            parameters['warehouse_id'] = parseInt(parameters['warehouse_id'], 10);
        }
        if (parameters['target_warehouse_id']) {
            parameters['target_warehouse_id'] = parseInt(parameters['target_warehouse_id'], 10);
        }

        Object.keys(parameters).forEach(key => {
            if (parameters[key] === "" || parameters[key] === undefined) {
                parameters[key] = null;
            }
        });
        
        return JSON.stringify(parameters);
    }
});