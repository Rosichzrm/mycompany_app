// static/js/ws.js - Финальная отказоустойчивая Enterprise-версия для HTMX 1.9.x
(function () {
    htmx.defineExtension('ws', {
        init: function (apiRef) {
            this.internalAPI = apiRef;
        },
        onEvent: function (name, evt) {
            if (name === "htmx:beforeProcessNode") {
                var parent = evt.target;
                var attributes = parent.attributes;
                for (var i = 0; i < attributes.length; i++) {
                    var attr = attributes[i];
                    if (attr.name === 'ws-connect') {
                        var wsUrl = attr.value;
                        if (wsUrl.indexOf('ws://') !== 0 && wsUrl.indexOf('wss://') !== 0) {
                            var protocol = window.location.protocol === 'https:' ? 'wss://' : 'ws://';
                            wsUrl = protocol + window.location.host + wsUrl;
                        }
                        var socket = new WebSocket(wsUrl);
                        socket.binaryType = 'blob';
                        
                        socket.onopen = function () {
                            parent.classList.add('ws-connected');
                            htmx.trigger(parent, 'ws:open', { socket: socket });
                        };
                        socket.onclose = function (e) {
                            parent.classList.remove('ws-connected');
                            htmx.trigger(parent, 'ws:close', { socket: socket, event: e });
                        };
                        socket.onerror = function (e) {
                            htmx.trigger(parent, 'ws:error', { socket: socket, event: e });
                        };
                        
                        var ext = this;
                        socket.onmessage = function (event) {
                            var response = event.data;
                            if (typeof response === 'string' && (response.indexOf('hx-swap-oob') !== -1 || response.indexOf('<') === 0)) {
                                
                                var parser = new DOMParser();
                                var doc = parser.parseFromString(response, 'text/html');
                                var nodes = Array.prototype.slice.call(doc.body.childNodes);
                                
                                nodes.forEach(function(child) {
                                    if (child.nodeType === 1) { 
                                        var senderId = child.getAttribute('data-sender-id');
                                        
                                        // 1. Автоматическое распределение стилей «свой/чужой»
                                        if (senderId && window.CURRENT_USER_ID && parseInt(senderId) === parseInt(window.CURRENT_USER_ID)) {
                                            child.classList.add('is-current-user');
                                        }
                                        
                                        var oobValue = child.getAttribute('hx-swap-oob');
                                        
                                        // СЦЕНАРИЙ А: Прилетело новое живое сообщение или картинка
                                        if (oobValue && oobValue.indexOf("#chat-history-container") !== -1) {
                                            var historyContainer = document.getElementById("chat-history-container");
                                            if (historyContainer) {
                                                child.removeAttribute('hx-swap-oob');
                                                historyContainer.prepend(child); // Вставляем в реверсивный низ
                                                historyContainer.scrollTop = 0;
                                            }
                                        } 
                                        // СЦЕНАРИЙ Б: ПРИЛЕТЕЛ СИГНАЛ ПЕРЕКРАСКИ ГАЛОЧЕК (msg-check-)
                                        else if (child.hasAttribute('id') && child.id.startsWith('msg-check-')) {
                                            // 🚀 АБСОЛЮТНЫЙ ОБОЙД БАГОВ HTMX: 
                                            // Находим существующую спан-зону галочки прямо по её ID
                                            var existingTickZone = document.getElementById(child.id);
                                            if (existingTickZone) {
                                                // Нативно и мгновенно заменяем старые иконки на зеленые галочки!
                                                // Это полностью исключает падение и перезагрузку сокетов!
                                                existingTickZone.innerHTML = child.innerHTML;
                                            }
                                        }
                                        // СЦЕНАРИЙ В: Редкие плановые Ajax-команды конструктора
                                        else {
                                            if (child.hasAttribute('id')) {
                                                var target = ext.internalAPI.getTarget(parent);
                                                var swapSpec = ext.internalAPI.getSwapSpecification(parent);
                                                ext.internalAPI.swap(target, child.outerHTML, swapSpec);
                                            }
                                        }
                                    }
                                });
                            }
                        };
                        parent.htmx_websocket = socket;
                    }
                }
            }
        }
    });

    document.addEventListener('submit', function (evt) {
        var form = evt.target;
        if (form && form.hasAttribute('ws-send')) {
            evt.preventDefault();
            var socketNode = htmx.closest(form, '[ws-connect]');
            if (socketNode && socketNode.htmx_websocket && socketNode.htmx_websocket.readyState === WebSocket.OPEN) {
                var inputs = form.querySelectorAll('[name]');
                var payload = {};
                inputs.forEach(function (input) {
                    if (input.type === 'checkbox' || input.type === 'radio') {
                        if (input.checked) payload[input.name] = input.value;
                    } else {
                        payload[input.name] = input.value;
                    }
                });
                socketNode.htmx_websocket.send(JSON.stringify(payload));
            }
        }
    });
})();