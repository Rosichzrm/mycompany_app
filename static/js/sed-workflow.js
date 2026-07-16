/* static\js\sed-workflow.js */
/**
 * =========================================================================
 * МОДУЛЬ СЭД: УПРАВЛЕНИЕ МАРШРУТАМИ, ЗАДАЧАМИ И МОДАЛЬНЫМИ ОКНАМИ
 * =========================================================================
 */
(function() {
    "use strict";

    /**
     * 1. АВТОМАТИЧЕСКАЯ ОЧИСТКА ЗАВИСШИХ ФОНОВ (BACKDROPS)
     * При AJAX-свапе окон превентивно зачищаем остаточные фоны, 
     * если они случайно зависли в памяти от прошлых действий Bootstrap.
     */
    document.body.addEventListener('htmx:afterSwap', function(evt) {
        const modalTargets = ["modals-here", "modal-content", "modal-content-target"];
        
        if (evt.detail && evt.detail.target && modalTargets.includes(evt.detail.target.id)) {
            document.querySelectorAll(".modal-backdrop").forEach(el => el.remove());
            document.body.style.overflow = "auto";
            document.body.classList.remove("modal-open");
            document.body.style.paddingRight = "0px";
        }
    });

    /**
     * 2. ДИНАМИЧЕСКИЙ РАСЧЕТ НУМЕРАЦИИ ЭТАПОВ (1, 2, 3...) В КОНСТРУКТОРЕ СЭД
     * Перехватывает запрос перед отправкой на бэкенд и вычисляет порядковый индекс шага.
     */
    document.body.addEventListener('htmx:configRequest', function(evt) {
        if (evt.target && evt.target.id === 'add-step-btn') {
            const existingSteps = document.querySelectorAll('select[name="assigned_role"]');
            evt.detail.parameters['index'] = existingSteps.length + 1;
        }
    });

    /**
     * 3. СЛУШАТЕЛЬ ТРИГГЕРА ЗАКРЫТИЯ ОКНА ОТ БЭКЕНДА (closeModal)
     * Срабатывает, когда FastAPI возвращает заголовок "HX-Trigger": "closeModal".
     */
    document.body.addEventListener('closeModal', function() {
        const modalElement = document.getElementById('modals-here');
        if (modalElement) {
            const modal = bootstrap.Modal.getInstance(modalElement);
            if (modal) {
                modal.hide();
            }
        }
    });

    /**
     * 4. ГАРАНТИРОВАННАЯ ОЧИСТКА КОНТЕНТА ПРИ СКРЫТИИ ОКНА
     * Полностью освобождает оперативную память от HTML-разметки старой модалки.
     */
    document.body.addEventListener('hidden.bs.modal', function(event) {
        if (event.target && event.target.id === 'modals-here') {
            const modalContent = document.getElementById('modal-content');
            if (modalContent) {
                modalContent.innerHTML = '';
            }
            // Дублирующий фикс очистки стилей body для предотвращения зависания прокрутки страницы
            document.body.style.overflow = "auto";
            document.body.classList.remove("modal-open");
        }
    });

})();