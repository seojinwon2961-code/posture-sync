import cv2


def main():
    # 0번 카메라 = 일반적으로 노트북 내장 웹캠
    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print("카메라를 열 수 없습니다.")
        return

    print("카메라가 정상적으로 연결되었습니다.")
    print("종료하려면 카메라 화면에서 Q 키를 누르세요.")

    while True:
        ret, frame = cap.read()

        if not ret:
            print("카메라 영상을 가져올 수 없습니다.")
            break

        # 좌우를 거울처럼 보이도록 반전
        frame = cv2.flip(frame, 1)

        # 화면 출력
        cv2.imshow("PostureSync - Camera Test", frame)

        # Q 키를 누르면 종료
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()